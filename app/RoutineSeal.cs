using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32;

namespace MuseWindows;

/// <summary>
/// Dónde vive el sello de las rutinas (<see cref="Routines"/>): un archivo junto a ellas, cifrado con la
/// protección de datos de Windows para esta cuenta, y una marca en el registro de que ya hubo sello.
/// </summary>
/// <remarks>
/// Sube el listón, no es un muro: otro programa de esta misma cuenta de Windows puede pedirle a Windows que
/// lo descifre. Lo que evita es que baste con escribir un archivo de texto para dejarle un encargo a Muse.
/// </remarks>
internal static class RoutineSeal
{
    private const string Key = @"Software\ZendrhaxLink", Value = "RoutinesSealed";
    private static readonly byte[] Extra = Encoding.UTF8.GetBytes("ZendrhaxLink.routines.seal");

    private static string File => Path.Combine(Paths.Data, "routines.seal");

    public static void Use()
    {
        Routines.SealReader = Read;
        Routines.SealWriter = Write;
        Routines.SealedBefore = Before;
        Routines.Sealing = true;
        Routines.Begin();
    }

    private static string? Read()
    {
        byte[] kept;
        try
        {
            kept = System.IO.File.ReadAllBytes(File);
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
            return null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return "";
        }
        return Open(kept) is { } plain ? Encoding.UTF8.GetString(plain) : "";
    }

    private static bool Write(string seal)
    {
        try
        {
            if (Close(Encoding.UTF8.GetBytes(seal)) is not { } kept) return false;
            var partial = File + ".tmp";
            System.IO.File.WriteAllBytes(partial, kept);
            System.IO.File.Move(partial, File, overwrite: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Paths.LogAppError(error);
            return false;
        }
        Note();
        return true;
    }

    // La marca es de la instalación de verdad: una copia de prueba, con su carpeta aparte, no la toca.
    private static bool Before()
    {
        if (Paths.IsSeparateCopy) return false;
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(Key);
            return key?.GetValue(Value) is int set && set == 1;
        }
        catch (Exception error) when (error is System.Security.SecurityException or UnauthorizedAccessException or IOException)
        {
            return false;
        }
    }

    private static void Note()
    {
        if (Paths.IsSeparateCopy) return;
        try
        {
            using var key = Registry.CurrentUser.CreateSubKey(Key);
            key.SetValue(Value, 1, RegistryValueKind.DWord);
        }
        catch (Exception error) when (error is System.Security.SecurityException or UnauthorizedAccessException or IOException)
        {
            Paths.LogAppError(error);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Blob
    {
        public int Size;
        public IntPtr Data;
    }

    private const int NoWindow = 0x1;      // CRYPTPROTECT_UI_FORBIDDEN

    [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool CryptProtectData(ref Blob plain, string? description, ref Blob extra, IntPtr reserved,
        IntPtr prompt, int flags, out Blob kept);

    [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool CryptUnprotectData(ref Blob kept, IntPtr description, ref Blob extra, IntPtr reserved,
        IntPtr prompt, int flags, out Blob plain);

    [DllImport("kernel32.dll")]
    private static extern IntPtr LocalFree(IntPtr memory);

    private static byte[]? Close(byte[] plain) => Through(plain, close: true);

    private static byte[]? Open(byte[] kept) => Through(kept, close: false);

    private static byte[]? Through(byte[] data, bool close)
    {
        var (given, extra) = (GCHandle.Alloc(data, GCHandleType.Pinned), GCHandle.Alloc(Extra, GCHandleType.Pinned));
        try
        {
            var input = new Blob { Size = data.Length, Data = given.AddrOfPinnedObject() };
            var salt = new Blob { Size = Extra.Length, Data = extra.AddrOfPinnedObject() };
            var done = close
                ? CryptProtectData(ref input, null, ref salt, IntPtr.Zero, IntPtr.Zero, NoWindow, out var output)
                : CryptUnprotectData(ref input, IntPtr.Zero, ref salt, IntPtr.Zero, IntPtr.Zero, NoWindow, out output);
            if (!done) return null;
            try
            {
                var result = new byte[output.Size];
                Marshal.Copy(output.Data, result, 0, output.Size);
                return result;
            }
            finally
            {
                LocalFree(output.Data);
            }
        }
        finally
        {
            given.Free();
            extra.Free();
        }
    }
}

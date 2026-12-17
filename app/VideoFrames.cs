using System.Runtime.InteropServices;

namespace MuseWindows;

/// <summary>
/// Los cuadros de un vídeo corto, con el lector de Windows (Media Foundation) y sin pasar por ningún archivo.
/// Las miniaturas de WinRT no sirven: pedidas juntas repiten el primer cuadro, y una a una tardan 0,3 s cada una.
/// </summary>
internal static class VideoFrames
{
    private const int FirstVideo = unchecked((int)0xFFFFFFFC), AllStreams = unchecked((int)0xFFFFFFFE);
    private const int EndOfStream = 2, Failed = 1;
    private const int MaxSide = 4096;

    private static readonly Guid MajorType = new("48eba18e-f8c9-4687-bf11-0a74c9f96a8f");
    private static readonly Guid SubType = new("f7e34c9a-42e8-4714-b74b-cb29d72c35e5");
    private static readonly Guid FrameSize = new("1652c33d-d6b2-4012-b834-72030849a37d");
    private static readonly Guid Stride = new("644b4e48-1e02-4516-b0eb-c01ca9d49ac6");
    private static readonly Guid Video = new("73646976-0000-0010-8000-00aa00389b71");
    private static readonly Guid Rgb32 = new("00000016-0000-0010-8000-00aa00389b71");
    private static readonly Guid Convert = new("fb394f3d-ccf1-42ee-bbb3-f9b845d5681d");     // del color del vídeo a RGB

    /// <summary>Un cuadro cada <paramref name="everyMs"/> o más, encogido hasta <paramref name="side"/>; como mucho
    /// <paramref name="most"/>. Con lo que dura cada uno de verdad: un vídeo lento tiene menos cuadros.</summary>
    public static (List<(byte[] Bgra, int Width, int Height)> Frames, double EachMs) Read(byte[] video, double everyMs, int side, int most)
    {
        var frames = new List<(byte[], int, int)>();
        double first = 0, last = 0;
        Marshal.ThrowExceptionForHR(MFStartup(0x00020070, 1 /* sin red */));
        System.Runtime.InteropServices.ComTypes.IStream? memory = null;
        object? stream = null, reader = null;
        try
        {
            memory = SHCreateMemStream(video, video.Length) ?? throw new OutOfMemoryException();
            Marshal.ThrowExceptionForHR(MFCreateMFByteStreamOnStream(memory, out stream));
            Marshal.ThrowExceptionForHR(MFCreateAttributes(out var wishes, 1));
            wishes.SetUINT32(Convert, 1);
            Marshal.ThrowExceptionForHR(MFCreateSourceReaderFromByteStream(stream, wishes, out var source));
            reader = source;
            source.SetStreamSelection(AllStreams, false);
            source.SetStreamSelection(FirstVideo, true);
            Marshal.ThrowExceptionForHR(MFCreateMediaType(out var wanted));
            wanted.SetGUID(MajorType, Video);
            wanted.SetGUID(SubType, Rgb32);
            source.SetCurrentMediaType(FirstVideo, IntPtr.Zero, wanted);
            source.GetCurrentMediaType(FirstVideo, out var given);
            given.GetUINT64(FrameSize, out var size);
            int width = (int)(size >> 32), height = (int)(size & 0xFFFFFFFF);
            if (width is < 1 or > MaxSide || height is < 1 or > MaxSide)
            {
                return (frames, everyMs);
            }
            // Negativo: la primera línea es la de abajo.
            var stride = given.GetUINT32(Stride, out var told) == 0 && told != 0 ? told : width * 4;
            while (frames.Count < most)
            {
                source.ReadSample(FirstVideo, 0, out _, out var flags, out var time, out var sample);
                if (sample is not null)
                {
                    var at = time / 10_000.0;
                    first = frames.Count == 0 ? at : first;
                    if (at - first >= frames.Count * everyMs - 1)
                    {
                        last = at;
                        frames.Add(Copy(sample, width, height, stride, side));
                    }
                    Marshal.ReleaseComObject(sample);
                }
                if ((flags & (EndOfStream | Failed)) != 0)
                {
                    break;
                }
            }
            return (frames, frames.Count > 1 ? Math.Max(everyMs, (last - first) / (frames.Count - 1)) : everyMs);
        }
        finally
        {
            if (reader is not null) Marshal.ReleaseComObject(reader);
            if (stream is not null) Marshal.ReleaseComObject(stream);
            if (memory is not null) Marshal.ReleaseComObject(memory);
            _ = MFShutdown();
        }
    }

    private static (byte[], int, int) Copy(ISample sample, int width, int height, int stride, int side)
    {
        sample.ConvertToContiguousBuffer(out var buffer);
        try
        {
            buffer.Lock(out var pixels, out _, out var length);
            try
            {
                var line = Math.Abs(stride);
                if (length < (long)line * (height - 1) + width * 4L)
                {
                    throw new InvalidDataException("The frame is shorter than it says");
                }
                var row = new byte[line];
                var whole = new byte[width * 4 * height];
                for (var y = 0; y < height; y++)
                {
                    Marshal.Copy(pixels + (stride < 0 ? height - 1 - y : y) * line, row, 0, width * 4);
                    row.AsSpan(0, width * 4).CopyTo(whole.AsSpan(y * width * 4));
                }
                return CursorArt.Shrink(whole, width, height, side);
            }
            finally
            {
                buffer.Unlock();
            }
        }
        finally
        {
            Marshal.ReleaseComObject(buffer);
        }
    }

    [DllImport("mfplat.dll")]
    private static extern int MFStartup(int version, int flags);

    [DllImport("mfplat.dll")]
    private static extern int MFShutdown();

    [DllImport("mfplat.dll")]
    private static extern int MFCreateAttributes(out IAttributes attributes, int size);

    [DllImport("mfplat.dll")]
    private static extern int MFCreateMediaType(out IAttributes type);

    [DllImport("shlwapi.dll")]
    [return: MarshalAs(UnmanagedType.Interface)]
    private static extern System.Runtime.InteropServices.ComTypes.IStream? SHCreateMemStream(byte[] content, int length);

    [DllImport("mfplat.dll")]
    private static extern int MFCreateMFByteStreamOnStream(System.Runtime.InteropServices.ComTypes.IStream stream, [MarshalAs(UnmanagedType.IUnknown)] out object bytes);

    [DllImport("mfreadwrite.dll")]
    private static extern int MFCreateSourceReaderFromByteStream([MarshalAs(UnmanagedType.IUnknown)] object bytes, IAttributes attributes,
        out IReader reader);

    // Las interfaces de Windows, con sus funciones en su orden: las que no se usan solo guardan el sitio.
    [ComImport, Guid("2cd2d921-c447-44a7-a13c-4adabfc247e3"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IAttributes
    {
        void Unused0();
        void Unused1();
        void Unused2();
        void Unused3();
        [PreserveSig] int GetUINT32(in Guid key, out int value);
        void GetUINT64(in Guid key, out ulong value);
        void Unused6();
        void Unused7();
        void Unused8();
        void Unused9();
        void Unused10();
        void Unused11();
        void Unused12();
        void Unused13();
        void Unused14();
        void Unused15();
        void Unused16();
        void Unused17();
        void SetUINT32(in Guid key, int value);
        void Unused19();
        void Unused20();
        void SetGUID(in Guid key, in Guid value);
    }

    [ComImport, Guid("70ae66f2-c809-4e4f-8915-bdcb406b7993"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IReader
    {
        void Unused0();
        void SetStreamSelection(int stream, [MarshalAs(UnmanagedType.Bool)] bool selected);
        void Unused2();
        void GetCurrentMediaType(int stream, out IAttributes type);
        void SetCurrentMediaType(int stream, IntPtr reserved, IAttributes type);
        void Unused5();
        void ReadSample(int stream, int control, out int actual, out int flags, out long time, out ISample? sample);
    }

    [ComImport, Guid("c40a00f2-b93a-4d80-ae8c-5a1c634f58e4"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ISample
    {
        void Unused0();
        void Unused1();
        void Unused2();
        void Unused3();
        void Unused4();
        void Unused5();
        void Unused6();
        void Unused7();
        void Unused8();
        void Unused9();
        void Unused10();
        void Unused11();
        void Unused12();
        void Unused13();
        void Unused14();
        void Unused15();
        void Unused16();
        void Unused17();
        void Unused18();
        void Unused19();
        void Unused20();
        void Unused21();
        void Unused22();
        void Unused23();
        void Unused24();
        void Unused25();
        void Unused26();
        void Unused27();
        void Unused28();
        void Unused29();
        void GetSampleFlags(out int flags);
        void SetSampleFlags(int flags);
        void GetSampleTime(out long time);
        void SetSampleTime(long time);
        void GetSampleDuration(out long duration);
        void SetSampleDuration(long duration);
        void GetBufferCount(out int count);
        void GetBufferByIndex(int index, out IBuffer buffer);
        void ConvertToContiguousBuffer(out IBuffer buffer);
    }

    [ComImport, Guid("045fa593-8799-42b8-bc8d-8968c6453507"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IBuffer
    {
        void Lock(out IntPtr pixels, out int most, out int length);
        void Unlock();
    }
}

using System.Diagnostics;
using System.Net.Http;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace MuseWindows;

/// <summary>Una versión publicada: su número, su página y, si trae instalador verificable, de dónde bajarlo.</summary>
public sealed record Release(Version Version, string Page, string? Installer, string? FileName, long Size, string? Sha256)
{
    /// <summary>La versión tal como se enseña: en Kai, base de upstream y serie
    /// («0.1.143-kai.1», con la serie en la cuarta parte de <see cref="Version"/>
    /// para poder comparar); una versión sin serie se enseña tal cual.</summary>
    public string Display => Version.Revision > 0
        ? $"{Version.ToString(3)}-kai.{Version.Revision}"
        : Version.ToString(3);

    /// <summary>De dónde bajar la firma del instalador (<c>.sig</c>), hecha con la clave de <see cref="UpdateKey"/>.</summary>
    public string? Signature { get; init; }

    /// <summary>Si la app puede instalarla sola: hay instalador, GitHub publica su huella y viene firmado.</summary>
    public bool CanInstall => Installer is not null && FileName is not null && Sha256 is not null && Size > 0
        && Signature is not null && UpdateKey.Public.Length > 0;
}

/// <summary>
/// Las actualizaciones de la app: consulta la última versión publicada en GitHub,
/// baja su instalador, comprueba que es el archivo publicado y lo ejecuta.
///
/// Solo se habla con GitHub y solo se pregunta por la última versión: no se
/// envía ningún dato del usuario ni del PC. Nada se instala sin que el usuario
/// lo pida.
/// </summary>
public static partial class Updater
{
    /// <summary>El repositorio público de la app. De ningún otro sitio se acepta un instalador.
    /// Kai: repositorio de distribución del fork. Antes de la primera release,
    /// la consulta devuelve 404 y CheckAsync lo trata como «sin datos», sin error.</summary>
    public const string Repository = "attoJPN/zendrhax-link-kai";

    private const string LatestUrl = "https://api.github.com/repos/" + Repository + "/releases/latest";
    private const string PagePrefix = "https://github.com/" + Repository + "/releases/";
    private const string DownloadPrefix = "https://github.com/" + Repository + "/releases/download/";
    private const long MaxInstallerBytes = 400L * 1024 * 1024;
    private const long MaxSignatureBytes = 4096;

    /// <summary>La versión de esta app.</summary>
    public static Version Current { get; } = Normalize(Assembly.GetExecutingAssembly().GetName().Version);

    /// <summary>Si las actualizaciones están activadas: sin repositorio de distribución
    /// (Kai, de momento) no se consulta nada y la interfaz lo dice sin dar error.</summary>
    public static bool Enabled => Repository.Length > 0;

    /// <summary>La versión tal como se enseña: en Kai lleva la serie
    /// («0.1.143-kai.1», en InformationalVersion), sin el hash del commit que
    /// el SDK añade tras «+». La numérica (<see cref="Current"/>) es para comparar.</summary>
    public static string CurrentDisplay { get; } = DisplayVersion();

    private static string DisplayVersion()
    {
        var informational = Assembly.GetExecutingAssembly()
            .GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion;
        var shown = informational?.Split('+')[0].Trim();
        return string.IsNullOrEmpty(shown) ? Current.ToString(3) : shown;
    }

    // Después de Current: los campos estáticos se inician en este orden y el cliente la usa.
    private static readonly HttpClient Http = CreateClient();

    /// <summary>La última versión publicada que se conoce; null si aún no se ha podido consultar.</summary>
    public static Release? Latest { get; private set; }

    /// <summary>Hay una versión publicada más nueva que esta.</summary>
    public static bool Available => Latest is not null && Latest.Version > Current;

    /// <summary>Se llama cuando cambia <see cref="Latest"/>, en el hilo que hizo la consulta.</summary>
    public static event Action? Changed;

    [GeneratedRegex(@"^sha256:([0-9a-fA-F]{64})$")]
    private static partial Regex Digest();

    // Kai: «v0.1.143-kai.1» (base de upstream + serie Kai). Sin serie también
    // vale, por si una release se publica con el formato de upstream.
    [GeneratedRegex(@"^v(\d+)\.(\d+)\.(\d+)(?:-kai\.(\d+))?$")]
    private static partial Regex Tag();

    private static HttpClient CreateClient()
    {
        var client = new HttpClient { Timeout = TimeSpan.FromSeconds(30) };
        // GitHub exige un User-Agent; lleva solo el nombre de la app y su versión.
        client.DefaultRequestHeaders.UserAgent.ParseAdd("ZendrhaxLink/" + Current.ToString(3));
        client.DefaultRequestHeaders.Accept.ParseAdd("application/vnd.github+json");
        return client;
    }

    // Cuatro partes: la cuarta es la serie Kai (AssemblyVersion la lleva), para
    // que kai.2 cuente como más nueva que kai.1 sobre la misma base.
    private static Version Normalize(Version? version) =>
        version is null
            ? new Version(0, 0, 0, 0)
            : new Version(version.Major, version.Minor, Math.Max(version.Build, 0), Math.Max(version.Revision, 0));

    /// <summary>
    /// Pregunta a GitHub por la última versión. Devuelve null si no se pudo (sin red, GitHub caído
    /// o una respuesta que no se entiende); nunca lanza por eso.
    /// </summary>
    public static async Task<Release?> CheckAsync(CancellationToken cancel = default)
    {
        if (Repository.Length == 0)
        {
            return null;   // 改: 配布リポジトリ未定の間は更新チェックしない
        }
        try
        {
            using var response = await Http.GetAsync(LatestUrl, cancel);
            if (!response.IsSuccessStatusCode)
            {
                return null;
            }
            var release = Parse(await response.Content.ReadAsStringAsync(cancel));
            if (release is not null)
            {
                Latest = release;
                Changed?.Invoke();
            }
            return release;
        }
        catch (Exception error) when (error is HttpRequestException or TaskCanceledException or IOException)
        {
            return null;
        }
    }

    /// <summary>Lo que interesa de la respuesta de GitHub; null si no describe una versión de esta app.</summary>
    public static Release? Parse(string json)
    {
        try
        {
            using var document = JsonDocument.Parse(json);
            var root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object ||
                !root.TryGetProperty("tag_name", out var tag) || tag.GetString() is not string name ||
                Tag().Match(name) is not { Success: true } tagMatch ||
                !int.TryParse(tagMatch.Groups[1].Value, out var major) ||
                !int.TryParse(tagMatch.Groups[2].Value, out var minor) ||
                !int.TryParse(tagMatch.Groups[3].Value, out var build) ||
                !int.TryParse(tagMatch.Groups[4].Success ? tagMatch.Groups[4].Value : "0", out var kai))
            {
                return null;
            }
            var page = root.TryGetProperty("html_url", out var url) && url.GetString() is string link &&
                       link.StartsWith(PagePrefix, StringComparison.Ordinal)
                ? link
                : PagePrefix + "latest";
            var found = new Release(new Version(major, minor, build, kai), page, null, null, 0, null);
            if (!root.TryGetProperty("assets", out var assets) || assets.ValueKind != JsonValueKind.Array)
            {
                return found;
            }
            // Kai: el instalador lleva «Kai» y la versión con su serie en el
            // nombre, y la firma cubre ese nombre. Sin serie, el de upstream.
            var expected = kai > 0
                ? $"ZendrhaxLink-Kai-Setup-{found.Display}.exe"
                : $"ZendrhaxLink-Setup-{found.Display}.exe";
            var matches = assets.EnumerateArray().Where(asset => asset.ValueKind == JsonValueKind.Object &&
                asset.TryGetProperty("name", out var candidate) && candidate.GetString() == expected).ToArray();
            if (matches.Length != 1) return found;
            var asset = matches[0];
            if (asset.TryGetProperty("browser_download_url", out var from) && from.GetString() is string source &&
                source == $"{DownloadPrefix}{name}/{expected}" &&
                asset.TryGetProperty("size", out var bytes) && bytes.ValueKind == JsonValueKind.Number && bytes.TryGetInt64(out var size) &&
                size is > 0 and <= MaxInstallerBytes)
            {
                var digest = asset.TryGetProperty("digest", out var sum) && sum.GetString() is string text
                    ? Digest().Match(text)
                    : Match.Empty;
                // La firma: un solo archivo «<instalador>.sig», pequeño y de la misma versión.
                var signed = expected + ".sig";
                var signatures = assets.EnumerateArray().Where(other => other.ValueKind == JsonValueKind.Object &&
                    other.TryGetProperty("name", out var called) && called.GetString() == signed).ToArray();
                var signature = signatures.Length == 1 &&
                                signatures[0].TryGetProperty("browser_download_url", out var at) &&
                                at.GetString() == $"{DownloadPrefix}{name}/{signed}" &&
                                signatures[0].TryGetProperty("size", out var length) && length.ValueKind == JsonValueKind.Number && length.TryGetInt64(out var bytesOf) &&
                                bytesOf is > 0 and <= MaxSignatureBytes
                    ? $"{DownloadPrefix}{name}/{signed}"
                    : null;
                return found with
                {
                    Installer = source, FileName = expected, Size = size,
                    Sha256 = digest.Success ? digest.Groups[1].Value.ToLowerInvariant() : null,
                    Signature = signature,
                };
            }
            return found;
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException)
        {
            return null;
        }
    }

    /// <summary>
    /// Baja el instalador a la carpeta temporal y comprueba tamaño y huella. Devuelve su ruta;
    /// lanza <see cref="InvalidDataException"/> si lo descargado no es el archivo publicado.
    /// </summary>
    public static Task<string> DownloadAsync(Release release, IProgress<double>? progress = null,
        CancellationToken cancel = default) =>
        DownloadAsync(release, Http, Path.Combine(Path.GetTempPath(), "ZendrhaxLink-update"),
            TimeSpan.FromSeconds(30), UpdateKey.Public, progress, cancel);

    internal static async Task<string> DownloadAsync(Release release, HttpClient client, string folder,
        TimeSpan idleTimeout, string publicKey, IProgress<double>? progress = null, CancellationToken cancel = default)
    {
        if (!release.CanInstall || publicKey.Length == 0)
        {
            throw new InvalidOperationException("esta versión no trae un instalador verificable");
        }
        Directory.CreateDirectory(folder);
        var target = Path.Combine(folder, release.FileName!);
        try
        {
            string signature;
            using (var asked = CancellationTokenSource.CreateLinkedTokenSource(cancel))
            {
                asked.CancelAfter(idleTimeout);
                using var signed = await client.GetAsync(release.Signature, HttpCompletionOption.ResponseHeadersRead, asked.Token);
                signed.EnsureSuccessStatusCode();
                var bytes = await signed.Content.ReadAsByteArrayAsync(asked.Token);
                if (bytes.Length > MaxSignatureBytes)
                {
                    throw new InvalidDataException("la firma publicada no es una firma");
                }
                signature = System.Text.Encoding.ASCII.GetString(bytes);
            }
            using var response = await client.GetAsync(release.Installer, HttpCompletionOption.ResponseHeadersRead, cancel);
            response.EnsureSuccessStatusCode();
            using var idle = CancellationTokenSource.CreateLinkedTokenSource(cancel);
            idle.CancelAfter(idleTimeout);
            using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            long done = 0;
            await using (var source = await response.Content.ReadAsStreamAsync(idle.Token))
            await using (var file = new FileStream(target, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                var buffer = new byte[1 << 16];
                int read;
                while ((read = await source.ReadAsync(buffer, idle.Token)) > 0)
                {
                    idle.CancelAfter(idleTimeout);
                    done += read;
                    if (done > release.Size)
                    {
                        throw new InvalidDataException("el instalador descargado es más grande que el publicado");
                    }
                    hash.AppendData(buffer, 0, read);
                    await file.WriteAsync(buffer.AsMemory(0, read), idle.Token);
                    progress?.Report((double)done / release.Size);
                }
            }
            idle.Token.ThrowIfCancellationRequested();
            var sum = hash.GetHashAndReset();
            var actual = Convert.ToHexString(sum).ToLowerInvariant();
            if (done != release.Size || actual != release.Sha256)
            {
                throw new InvalidDataException("el instalador descargado no coincide con el publicado");
            }
            // GitHub da el archivo y su huella; la firma la da solo quien tiene la clave, que no está en GitHub.
            if (!Signed(release.FileName!, sum, signature, publicKey))
            {
                throw new InvalidDataException("el instalador no viene firmado por quien hace la app; no se instala");
            }
            Checked[target] = actual;
            return target;
        }
        catch
        {
            TryDelete(target);
            throw;
        }
    }

    /// <summary>Lo que se firma: el nombre del instalador (con su versión) y su huella. Así una versión
    /// vieja, firmada en su día, no se puede volver a publicar como si fuera nueva.</summary>
    internal static byte[] SignedText(string fileName, byte[] digest) =>
        System.Text.Encoding.UTF8.GetBytes($"zendrhax-link-update\n{fileName}\n{Convert.ToHexString(digest).ToLowerInvariant()}");

    /// <summary>Si <paramref name="signature"/> (base64) firma ese instalador, con ese nombre y esa huella
    /// SHA-256, con la clave pública <paramref name="publicKey"/> (ECDSA P-256).</summary>
    internal static bool Signed(string fileName, byte[] digest, string signature, string publicKey)
    {
        try
        {
            using var key = ECDsa.Create();
            key.ImportSubjectPublicKeyInfo(Convert.FromBase64String(publicKey), out _);
            return key.VerifyData(SignedText(fileName, digest), Convert.FromBase64String(signature.Trim()),
                                  HashAlgorithmName.SHA256);
        }
        catch (Exception error) when (error is FormatException or CryptographicException)
        {
            return false;
        }
    }

    /// <summary>
    /// Lanza el instalador ya comprobado: cierra la app, la actualiza y la vuelve a abrir.
    /// Quien llama debe cerrar la app justo después.
    /// </summary>
    public static void Install(string installer)
    {
        // Entre comprobarlo y lanzarlo, otro programa podría cambiar el archivo. Se vuelve a mirar, y mientras
        // está abierto así nadie puede escribirlo, borrarlo ni ponerle otro encima.
        using var held = OpenChecked(installer);
        Process.Start(new ProcessStartInfo(installer)
        {
            UseShellExecute = false,
            ArgumentList = { "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1" },
        });
    }

    /// <summary>La huella de cada instalador que pasó todas las comprobaciones al bajarlo.</summary>
    private static readonly System.Collections.Concurrent.ConcurrentDictionary<string, string> Checked = new();

    /// <summary>Abre el instalador impidiendo que cambie y comprueba que sigue siendo el que se verificó.</summary>
    internal static FileStream OpenChecked(string installer)
    {
        var held = new FileStream(installer, FileMode.Open, FileAccess.Read, FileShare.Read);
        try
        {
            if (!Checked.TryGetValue(installer, out var expected)
                || Convert.ToHexString(SHA256.HashData(held)).ToLowerInvariant() != expected)
            {
                throw new InvalidDataException("el instalador cambió después de comprobarlo; no se instala");
            }
            return held;
        }
        catch
        {
            held.Dispose();
            throw;
        }
    }

    /// <summary>Abre en el navegador la página de la versión, siempre dentro del repositorio de la app.</summary>
    public static void OpenPage(Release? release)
    {
        var page = release?.Page is string link && link.StartsWith(PagePrefix, StringComparison.Ordinal)
            ? link
            : PagePrefix + "latest";
        Process.Start(new ProcessStartInfo(page) { UseShellExecute = true });
    }

    /// <summary>Borra los instaladores de actualizaciones anteriores.</summary>
    public static void CleanUp()
    {
        try
        {
            var folder = Path.Combine(Path.GetTempPath(), "ZendrhaxLink-update");
            if (Directory.Exists(folder))
            {
                Directory.Delete(folder, recursive: true);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }

    private static void TryDelete(string path)
    {
        try
        {
            File.Delete(path);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }
}

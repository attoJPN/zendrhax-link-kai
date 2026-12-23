// Sustitutos mínimos para ejecutar la lógica de la app sin WinUI ni datos de usuario.
namespace Microsoft.UI.Xaml { public enum Visibility { Visible, Collapsed } }

namespace Microsoft.UI.Dispatching
{
    public sealed class DispatcherQueue
    {
        public void TryEnqueue(Action action) => action();
        public TimerStub CreateTimer() => new();
    }

    public sealed class TimerStub
    {
        public TimeSpan Interval { get; set; }
        public bool IsRepeating { get; set; }
        public Action<object, object>? Tick { get; set; }
        public void Start() => throw new NotSupportedException();
    }
}

namespace MuseWindows
{
    internal static class Paths
    {
        public static string Data => throw new NotSupportedException();
        public static string State => throw new NotSupportedException();
        public static string ActivityLog => throw new NotSupportedException();
        public static string EngineLog => throw new NotSupportedException();
        public static string? FindEngine() => throw new NotSupportedException();
        public static string EnginePython(string engine) => throw new NotSupportedException();
        public static void LogAppError(Exception error) => throw error;
        public static void LogAppNote(string note) { }
    }

    // Kai: EngineClient lee estos ajustes; en las pruebas valen los de fábrica.
    internal static class AppSettings
    {
        public static (string Id, string Title) CallChat { get; set; } = ("", "");
        public static bool KeepChatTarget { get; set; }
        public static (string Title, string Process) ScreenshotWindow { get; set; } = ("", "");
        public static bool TenVoice { get; set; }
        public static bool MicGate { get; set; } = true;
        public static bool CallHeadphones { get; set; }
    }

    internal static class Loc
    {
        public static string T(string value, params object[] args) => string.Format(value, args);
        public static string DayAndTime(DateTimeOffset when) => when.ToString();
        public static string Time(DateTimeOffset when) => when.ToString();
    }
}

internal sealed class FakeHandler(Stream stream) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancel) =>
        Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new StreamContent(stream) });
}

/// <summary>Responde según la dirección: la firma por un lado, el instalador por otro.</summary>
internal sealed class RoutedHandler(Func<Uri, Stream> answer) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancel) =>
        Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new StreamContent(answer(request.RequestUri!)) });
}

internal sealed class StalledStream : MemoryStream
{
    public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken cancel = default)
    {
        await Task.Delay(Timeout.Infinite, cancel);
        return 0;
    }
}

using Microsoft.UI.Dispatching;

namespace MuseWindows;

/// <summary>
/// La mascota en directo: durante una llamada con vídeo enseña a Muse hablando de verdad, en vez de una animación.
/// El vídeo baja de Muse y pasa por aquí de largo: se abre (<c>LiveVideo</c>), se dibuja y se tira. No se guarda.
/// </summary>
public partial class App
{
    private const int LiveQuietMs = 1500;           // sin cuadros ese tiempo: vuelve la animación

    private readonly object _liveLock = new();
    private LiveVideo? _liveVideo;                  // el de la llamada en curso
    private Sprite? _liveNext;                      // el cuadro que espera a la interfaz: solo el último
    private int _liveGround;
    private long _liveAt;
    private DispatcherQueueTimer? _liveWatch;

    private void WatchLive()
    {
        _liveWatch = _ui.CreateTimer();
        _liveWatch.Interval = TimeSpan.FromMilliseconds(500);
        _liveWatch.Tick += (_, _) =>
        {
            if (!_engine.InCall || Environment.TickCount64 - _liveAt > LiveQuietMs)
            {
                _liveWatch.Stop();
                _mascot.Live(null);
            }
        };
        _engine.CallVideo += OnLiveUnit;
        _engine.CallChanged += () =>
        {
            if (!_engine.InCall)
            {
                EndLive();
            }
        };
    }

    /// <summary>Un trozo del vídeo, recién llegado del motor. Fuera del hilo de la interfaz.</summary>
    private void OnLiveUnit(byte[] unit)
    {
        if (_quitting)
        {
            return;
        }
        lock (_liveLock)
        {
            (_liveVideo ??= new LiveVideo(OnLiveFrame)).Push(unit);
        }
    }

    /// <summary>Un cuadro ya abierto, en el hilo del decodificador: se convierte ahí y a la interfaz solo va el dibujo.</summary>
    private void OnLiveFrame(LiveVideo.Frame frame)
    {
        var side = _mascotPixels;
        if (_quitting || side <= 0 || !_mascot.Visible)
        {
            return;                 // nadie la ve: el cuadro se tira sin más
        }
        Sprite drawn;
        try
        {
            drawn = LivePicture.Figure(frame.Nv12, frame.Stride, frame.Rows, frame.Width, frame.Height, side, ref _liveGround);
        }
        catch (InvalidDataException)
        {
            return;
        }
        if (Interlocked.Exchange(ref _liveNext, drawn) is null)
        {
            _ui.TryEnqueue(ShowLive);       // si la interfaz va despacio se salta cuadros, no se le amontonan
        }
    }

    private void ShowLive()
    {
        var drawn = Interlocked.Exchange(ref _liveNext, null);
        if (drawn is null || _quitting || !_engine.InCall)
        {
            return;
        }
        _mascot.Live(drawn);
        if (_mascot.IsLive)
        {
            _liveAt = Environment.TickCount64;
            _liveWatch?.Start();
        }
    }

    private void EndLive()
    {
        LiveVideo? video;
        lock (_liveLock)
        {
            (video, _liveVideo) = (_liveVideo, null);
        }
        _liveGround = 0;
        Interlocked.Exchange(ref _liveNext, null);
        _liveWatch?.Stop();
        _mascot.Live(null);
        if (video is not null)
        {
            _ = Task.Run(video.Dispose);        // espera a su hilo: no en el de la interfaz
        }
    }
}

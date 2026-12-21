using Microsoft.UI.Dispatching;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;

namespace MuseWindows;

/// <summary>
/// La pregunta al usuario, para alguien que no sabe leer un comando: qué quiere
/// hacer Muse, para qué dice que lo quiere y de qué conviene estar avisado. Lo
/// exacto (el comando entero) se muestra de entrada. Cerrar la ventana es no permitir.
/// Si el tiempo se acaba, el motor la cierra.
/// </summary>
public sealed partial class ApprovalWindow : Window
{
    // Una ventana que aparece de golpe no debe aceptar el clic o la tecla que iba a otra cosa.
    private static readonly TimeSpan ArmDelay = TimeSpan.FromMilliseconds(800);

    private readonly DispatcherQueueTimer _clock;
    private readonly DateTimeOffset _deadline;
    private DateTimeOffset _shown = DateTimeOffset.Now;
    private bool _answered;
    private readonly bool _task;
    private readonly bool _sameControl;     // «Activar»: el permiso de 3 minutos vale solo para ese control
    private int _height = 440;
    private AskRequest? _request;
    private ViewerWindow? _viewer;

    /// <summary>"allow", "always" o "deny".</summary>
    public event Action<string>? Decided;

    public ApprovalWindow(AskRequest request)
    {
        InitializeComponent();
        AppSettings.ApplyTheme(this);
        Title = Loc.T("Muse pide permiso");
        Loc.Apply(Content);
        Explain(request);
        _task = request.Command == "screen.input" && request.Action == "task";
        _sameControl = _task && request.Steps.Any(step => step.Do is "invoke" or "toggle");
        RememberBox.Visibility = ShowIf(request.CanRemember || _task);
        if (_task)
        {
            RememberBox.Content = _sameControl
                ? Loc.T("Permitir activar este mismo control durante 3 minutos")
                : Loc.T("Permitir esta acción en esta ventana durante 3 minutos");
            _height += 45;
        }
        AllowButton.IsEnabled = false;
        _deadline = DateTimeOffset.Now.AddSeconds(request.TimeoutSeconds);

        AppWindow.SetIcon(Paths.Icon);
        if (AppWindow.Presenter is OverlappedPresenter presenter)
        {
            presenter.IsAlwaysOnTop = true;
            presenter.IsMaximizable = false;
            presenter.IsMinimizable = false;
        }

        _clock = DispatcherQueue.CreateTimer();
        _clock.Interval = TimeSpan.FromMilliseconds(250);
        _clock.Tick += (_, _) =>
        {
            if (!AllowButton.IsEnabled && DateTimeOffset.Now - _shown >= ArmDelay)
            {
                AllowButton.IsEnabled = true;
            }
            ShowCountdown();
        };
        ShowCountdown();
        Closed += (_, _) =>
        {
            _clock.Stop();
            _viewer?.Close();
            Answer("deny");
        };
    }

    public void Present()
    {
        Win32.ResizeAndCenter(this, 620, _height);
        // También al volver a ella con «Revisar solicitud»: un doble clic allí no debe acabar en «Permitir».
        AllowButton.IsEnabled = false;
        _shown = DateTimeOffset.Now;
        _clock.Start();
        Activate();
        Win32.SetForegroundWindow(Win32.Handle(this));
        DenyButton.Focus(FocusState.Programmatic);
    }

    /// <summary>El motor ya no espera respuesta (se acabó el tiempo o la app se cierra).</summary>
    public void CloseWithoutAnswer()
    {
        _answered = true;
        Close();
    }

    private void ShowCountdown()
    {
        var left = _deadline - DateTimeOffset.Now;
        if (left <= TimeSpan.Zero && !_answered)
        {
            CloseWithoutAnswer();
            return;
        }
        var seconds = Math.Max(0, (int)Math.Ceiling(left.TotalSeconds));
        var clock = $"{seconds / 60}:{seconds % 60:00}";
        CountdownText.Text = Loc.T("Si no respondes en {0}, no se hará.", clock);
    }

    /// <summary>Rellena la ventana según lo que pide Muse.</summary>
    private void Explain(AskRequest request)
    {
        var isCommand = request.Command is "system.run" or "system.admin";
        var isEdit = request.Command == "file.edit";
        var isRestore = request.Command == "file.restore";
        var isCreate = request.Command == "file.create";
        var isFile = isEdit || isRestore || isCreate || request.Command is "file.read" or "file.write" or "file.text" or "file.view" or "file.doc";
        // De un archivo nuevo se enseña cómo empieza: el motor lo manda tras la ruta y una línea en blanco.
        var cut = request.Detail.IndexOf("\n\n", StringComparison.Ordinal);
        var isWrite = request.Command == "file.write";
        var beginning = (isCreate || isWrite) && cut >= 0 ? request.Detail[(cut + 2)..] : "";
        var isSearch = request.Command is "file.glob" or "file.grep";
        var isScreen = request.Command is "screen.capture" or "screen.read";
        var isInput = request.Command == "screen.input";
        var isMcp = request.Command.StartsWith("mcp.", StringComparison.Ordinal);
        var isPcTool = PcTools.Is(request.Command);
        var isClip = request.Command == "clipboard.write";
        var admin = request.Command == "system.admin";
        (TitleText.Text, KindIcon.Glyph) = request.Command switch
        {
            "system.run" => (Loc.T("Muse quiere ejecutar un comando en tu PC"), "\uE756"),
            "system.admin" => (Loc.T("Muse quiere hacer un cambio como administrador"), "\uE7EF"),
            "screen.capture" => (Loc.T("Muse quiere ver tu pantalla"), "\uE7F4"),
            "screen.read" => (Loc.T("Muse quiere leer lo que hay en una ventana"), "\uE7F4"),
            "screen.input" when request.Action is "direct" or "task" =>
                (Loc.T("Muse quiere activar un control sin mover el ratón"), "\uE962"),
            "screen.input" => (Loc.T("Muse quiere usar el ratón y el teclado"), "\uE962"),
            "file.read" or "file.text" => (Loc.T("Muse quiere leer un archivo tuyo"), "\uE8E5"),
            "file.doc" => (Loc.T("Muse quiere leer un documento tuyo"), "\uE8A5"),
            "file.view" => (Loc.T("Muse quiere ver una imagen o un documento tuyo"), "\uEB9F"),
            "file.glob" => (Loc.T("Muse quiere ver qué archivos tienes"), "\uE721"),
            "file.grep" => (Loc.T("Muse quiere buscar un texto en tus archivos"), "\uE721"),
            "file.write" or "file.create" when request.Action == "overwrite" =>
                (Loc.T("Muse quiere reemplazar un archivo tuyo"), "\uE70F"),
            "file.write" or "file.create" => (Loc.T("Muse quiere crear un archivo en tu PC"), "\uE70F"),
            "file.edit" => (Loc.T("Muse quiere cambiar un archivo tuyo"), "\uE70F"),
            "file.restore" when request.Action == "remove" =>
                (Loc.T("Muse quiere deshacer un cambio quitando un archivo que creó"), "\uE7A7"),
            "file.restore" => (Loc.T("Muse quiere devolver un archivo a como estaba antes"), "\uE7A7"),
            "pc.network" => (Loc.T("Muse quiere conectar con otro equipo"), "\uE968"),
            _ when isPcTool => (PcTools.Title(request.Command, request.Action), PcTools.Glyph(request.Command)),
            _ when isMcp => (Loc.T("Muse quiere usar una herramienta de «{0}»", request.Where), "\uE943"),
            _ => (request.Title, "\uE9CE"),
        };
        AdminBar.IsOpen = admin;

        // Para qué: la palabra de Muse. Sin ella, lo exacto se enseña abierto.
        ReasonCard.Visibility = ShowIf(isCommand || isScreen || isInput || isSearch || isEdit || isRestore || isCreate || isMcp || isPcTool);
        var explained = request.Reason.Length > 0;
        ReasonCaption.Visibility = ShowIf(explained);
        ReasonText.Text = explained ? request.Reason : Loc.T("Muse no ha explicado para qué lo quiere.");
        if (!explained)
        {
            ReasonText.Opacity = .8;
        }

        FileCard.Visibility = ShowIf(isFile);
        if (isFile)
        {
            var name = Path.GetFileName(request.Text);
            FileNameText.Text = name.Length > 0 ? name : request.Text;
            var folder = Path.GetDirectoryName(request.Text) ?? "";
            FileFolderText.Text = folder.Length > 0 ? Loc.T("En {0}", folder) : "";
            FileFolderText.Visibility = ShowIf(folder.Length > 0);
        }
        if (request.Command == "pc.network")
        {
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = "\uE968";
            FileNameText.Text = request.Text;
            FileFolderText.Text = Loc.T("Para abrir {0}", request.Where);
            FileFolderText.Visibility = Visibility.Visible;
        }
        if (isPcTool)
        {
            // Qué va a pasar, en una frase: es lo que el dueño necesita para decidir.
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = PcTools.Glyph(request.Command);
            FileNameText.Text = PcTools.What(request.Command, request.Action, request.Text, request.Where);
            FileFolderText.Visibility = Visibility.Collapsed;
        }
        if (isMcp)
        {
            // Qué herramienta, con su nombre de verdad, y de qué servidor.
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = "\uE943";
            FileNameText.Text = request.Action;
            FileFolderText.Text = Loc.T("Del servidor MCP «{0}», un programa de este PC", request.Where);
            FileFolderText.Visibility = Visibility.Visible;
        }
        if (isSearch)
        {
            // Qué busca y dónde: es lo que el dueño necesita para decidir.
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = "\uE721";
            FileNameText.Text = request.Command == "file.glob"
                ? Loc.T("Archivos con el nombre «{0}»", request.Text)
                : Loc.T("El texto «{0}»", request.Text);
            var oneFile = request.Action == "file";
            FileFolderText.Text = oneFile
                ? Loc.T("En el archivo {0}", request.Where)
                : Loc.T("En la carpeta {0} y las que tiene dentro", request.Where);
            RememberBox.Content = oneFile
                ? Loc.T("No volver a preguntarme por búsquedas en este archivo")
                : Loc.T("No volver a preguntarme por búsquedas en esta carpeta");
        }
        else if (request.Command == "screen.read")
        {
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = "\uE7F4";
            FileNameText.Text = request.Text.Length > 0
                ? Loc.T("La ventana «{0}»", request.Text)
                : Loc.T("La ventana que tengas delante");
            FileFolderText.Text = request.Action == "ocr"
                ? Loc.T("Windows leerá también el texto visible en una imagen de la ventana. Muse recibirá el texto reconocido.")
                : Loc.T("Muse recibirá sus botones, casillas y textos, por escrito. No aparece nada en el chat.");
        }
        else if (isScreen)
        {
            // La misma tarjeta dice qué se va a ver: una pantalla, todas o una sola ventana.
            FileCard.Visibility = Visibility.Visible;
            FileIcon.Glyph = "\uE7F4";
            FileNameText.Text = request.Action switch
            {
                "window" => Loc.T("La ventana «{0}»", request.Text),
                "all" => Loc.T("Todas tus pantallas"),
                _ when request.Text.Length > 0 => Loc.T("Tu pantalla {0}", request.Text),
                _ => Loc.T("Tu pantalla principal"),
            };
            FileFolderText.Text = Loc.T("Muse recibirá una imagen de lo que se vea en ese momento.");
        }

        var steps = request.Steps.Select((step, at) => $"{at + 1}. {Describe(step)}").ToList();
        StepsList.ItemsSource = steps;
        StepsPanel.Visibility = ShowIf(steps.Count > 0);

        var hints = request.Hints.Select(Loc.T).ToList();
        if (isInput && request.Action == "task")
        {
            hints.Insert(0, _sameControl
                ? Loc.T("El permiso temporal cubre hasta 10 veces este mismo control en esta ventana de {0}, nunca otro botón. Para revocarlo, pausa a Muse.", request.Where)
                : Loc.T("El permiso temporal cubre hasta 10 acciones del mismo tipo en cualquier control de esta ventana de {0}. Muse identifica la tarea. Para revocarlo, pausa a Muse.", request.Where));
        }
        if (request.Action == "overwrite")
        {
            hints.Add(Loc.T("El archivo ya existe y se reemplaza. Antes se guarda una copia de cómo está ahora (si no pasa de 100 MB)"));
        }
        if (isRestore)
        {
            if (request.Action != "remove" && DateTimeOffset.TryParse(request.Where, out var saved))
            {
                hints.Add(Loc.T("Vuelve a como estaba el {0}", Loc.DayAndTime(saved)));
            }
            hints.Add(Loc.T("Antes se guarda una copia de cómo está ahora, por si quieres volver atrás"));
        }
        HintsList.ItemsSource = hints;
        HintsPanel.Visibility = ShowIf(hints.Count > 0);

        WhereText.Text = Loc.T("Se ejecuta en la carpeta {0}", request.Where);
        WhereText.Visibility = ShowIf(isCommand && request.Where.Length > 0);

        // Un archivo ya se ve entero arriba; lo demás guarda aquí su texto exacto.
        // Un cambio enseña abierto lo que se quita (-) y lo que se pone (+).
        var showsText = isEdit || beginning.Length > 0 || isClip;
        DetailExpander.Visibility = ShowIf(showsText || (!isFile && !isScreen && !isSearch && !isPcTool));
        DetailExpander.Header = isEdit ? Loc.T("Lo que cambia: se quita (-) y se pone (+)")
            : isClip ? Loc.T("El texto que deja en el portapapeles")
            : isCreate ? Loc.T("Lo que se escribe en el archivo")
            : isWrite ? Loc.T("Lo que se escribe en esta parte")
            : isMcp ? Loc.T("Los datos que se le mandan")
            : Loc.T(isCommand ? "Ver el comando exacto" : "Ver los detalles");
        DetailExpander.IsExpanded = !isInput || steps.Count == 0;
        DetailText.Text = isCommand || isMcp || isClip ? request.Text : isCreate || isWrite ? beginning : request.Detail;
        _request = request;
        WholeButton.Visibility = ShowIf(request.Full.Length > 0 || request.Changes.Length > 0);
        if (request.Changes.Length > 0 && request.Full.Length == 0)
        {
            ((WholeButton.Content as Microsoft.UI.Xaml.Controls.StackPanel)!.Children[1] as Microsoft.UI.Xaml.Controls.TextBlock)!.Text =
                Loc.T("Ver todos los cambios");
        }

        var changed = showsText ? Math.Min(DetailText.Text.Split('\n').Length, 12) : 0;
        _height = 400 + (admin ? 90 : 0) + (isScreen || isSearch || isPcTool ? 20 : 0) + (showsText ? 150 + 18 * changed : 0) + (hints.Count > 0 ? 40 + 24 * hints.Count : 0)
                  + (isCommand ? 142 : 0) + (request.CanRemember ? 30 : 0)
                  + (steps.Count > 0 ? 20 + 26 * Math.Min(steps.Count, 8) : 0) + (isInput ? 40 : 0);
    }

    /// <summary>Un paso con el ratón o el teclado, contado para quien no es técnico.</summary>
    private static string Describe(AskStep step) => step.Do switch
    {
        "focus" => Loc.T("Traer al frente la ventana «{0}»", step.Where),
        "invoke" or "select" or "toggle" or "expand" or "collapse" => In(ApprovalAction.Label(step.Do), step),
        "click" => In(Loc.T("Hacer clic"), step),
        "double_click" => In(Loc.T("Hacer doble clic"), step),
        "right_click" => In(Loc.T("Hacer clic con el botón derecho"), step),
        "move" => In(Loc.T("Mover el ratón"), step),
        "drag" when step.Text.Length > 0 => Loc.T("Arrastrar con el ratón desde «{0}» hasta «{1}»",
            step.Where.Length > 0 ? step.Where : "?", step.Text),
        "drag" => In(Loc.T("Arrastrar con el ratón"), step),
        "scroll" when step.Amount < 0 => In(Loc.T("Desplazar hacia arriba"), step),
        "scroll" => In(Loc.T("Desplazar hacia abajo"), step),
        "type" when step.Where.Length > 0 => Loc.T("Escribir en «{0}»: {1}", step.Where, step.Text.Replace("\n", " ↵ ")),
        "type" => Loc.T("Escribir: {0}", step.Text.Replace("\n", " ↵ ")),
        "key" when step.Paste.Length > 0 => Loc.T("Pulsar {0} en «{1}». {2}", step.Keys,
            step.Where.Length > 0 ? step.Where : "?", Pasted(step)),
        "key" when step.Where.Length > 0 => Loc.T("Pulsar {0} en «{1}»", step.Keys, step.Where),
        "key" => Loc.T("Pulsar {0}", step.Keys),
        "wait" => Loc.T("Esperar un momento"),
        "wait_for" => Loc.T("Esperar a que aparezca «{0}»", step.Where),
        "wait_gone" => Loc.T("Esperar a que desaparezca «{0}»", step.Where),
        "stop_if" => Loc.T("Parar si aparece «{0}»", step.Where),
        _ => step.Do,
    };

    /// <summary>Lo que se pegaría: Ctrl+V por sí solo no dice qué va a salir.</summary>
    private static string Pasted(AskStep step) => step.Paste switch
    {
        "text" => Loc.T("Pega: {0}", step.Text.Replace("\r", "").Replace("\n", " ↵ ")),
        "files" => Loc.T("Pega archivos: {0}", step.Text),
        "image" => Loc.T("Pega una imagen"),
        "empty" => Loc.T("El portapapeles está vacío"),
        "private" => Loc.T("Pega algo que tu gestor de contraseñas marcó como privado"),
        _ => Loc.T("No se pudo ver qué hay en el portapapeles"),
    };

    private static string In(string action, AskStep step) =>
        step.Where.Length > 0 ? Loc.T("{0} en «{1}»", action, step.Where) : action;

    private static Visibility ShowIf(bool shown) => shown ? Visibility.Visible : Visibility.Collapsed;

    private void OnRememberChanged(object sender, RoutedEventArgs e) =>
        AllowButton.Content = RememberBox.IsChecked == true ? (_task ? Loc.T("Permitir por 3 minutos") : Loc.T("Permitir siempre")) : Loc.T("Permitir una vez");

    private void OnAllow(object sender, RoutedEventArgs e) =>
        AnswerAndClose(RememberBox.Visibility == Visibility.Visible && RememberBox.IsChecked == true ? (_task ? "task" : "always") : "allow");

    private void OnDeny(object sender, RoutedEventArgs e) => AnswerAndClose("deny");

    /// <summary>El archivo entero y lo que cambia, en otra ventana; decidir sigue siendo aquí.</summary>
    private void OnSeeWhole(object sender, RoutedEventArgs e)
    {
        if (_request is null)
        {
            return;
        }
        if (_viewer is null)
        {
            var cut = _request.Detail.IndexOf("\n\n", StringComparison.Ordinal);
            var path = cut >= 0 ? _request.Detail[..cut] : _request.Text;
            _viewer = new ViewerWindow(path, _request.Full, _request.Changes);
            _viewer.Closed += (_, _) => _viewer = null;
        }
        _viewer.Present();
    }

    private void AnswerAndClose(string decision)
    {
        Answer(decision);
        Close();
    }

    private void Answer(string decision)
    {
        if (_answered)
        {
            return;
        }
        _answered = true;
        Decided?.Invoke(DateTimeOffset.Now >= _deadline ? "deny" : decision);
    }
}

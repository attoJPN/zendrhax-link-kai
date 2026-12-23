using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.ApplicationModel.DataTransfer;
using Windows.Storage;
using Windows.Storage.Streams;

namespace MuseWindows;

/// <summary>Lo que no es texto en el chat rápido: lo que el dueño adjunta, y las imágenes, enlaces y botones de Muse.</summary>
public sealed partial class QuickChatWindow
{
    private const int MostFiles = 5;

    private readonly Dictionary<int, TalkLine> _previews = [];
    private readonly Dictionary<int, TalkLine> _shots = [];     // fotos de pantalla en camino, por su número
    private readonly List<string> _files = [];
    private byte[]? _picture;

    // --- Adjuntar ---

    /// <summary>Lo que ofrece el botón de adjuntar: un archivo, un recorte de la pantalla, dictar con la voz, llamar o «Solo actuar».</summary>
    private MenuFlyout More()
    {
        var menu = new MenuFlyout { Placement = Microsoft.UI.Xaml.Controls.Primitives.FlyoutPlacementMode.TopEdgeAlignedLeft };
        foreach (var (text, glyph, run) in new (string, string, Action)[]
                 {
                     (Loc.T("Adjuntar una imagen o un archivo"), "\uE723", () => OnAttach(this, new RoutedEventArgs())),
                     (Loc.T("Recortar un trozo de la pantalla"), "\uE8C6", Snip),
                     (Loc.T("Enviar una foto de la pantalla"), "\uE722", SendScreenshot),
                     (Loc.T("Dictar con la voz"), "\uE720", Dictate),
                     (Loc.T("Llamar a Muse por voz"), CallTexts.Phone, Call),
                     (Loc.T("Solo actuar: Muse escucha y hace, sin hablar"), CallTexts.Act, ActOnly),
                 })
        {
            var item = new MenuFlyoutItem { Text = text, Icon = new FontIcon { Glyph = glyph } };
            item.Click += (_, _) => run();
            menu.Items.Add(item);
        }
        return menu;
    }

    private void OnScreenshot(object sender, RoutedEventArgs e) => SendScreenshot();

    /// <summary>
    /// Manda una foto de la pantalla al chat (stream-companion): la pantalla entera o solo la ventana
    /// elegida en Configuración, según el ajuste. La hace el motor con las mismas exclusiones que la foto
    /// que pide Muse, así que las apps excluidas y los gestores de contraseñas quedan fuera; si la ventana
    /// elegida no está, no sale ninguna foto. Lo que haya escrito en la caja va de pie de foto. En pausa no
    /// sale, igual que una llamada: el motor también la rechaza, pero aquí se dice sin esperar.
    /// </summary>
    public void SendScreenshot()
    {
        if (_engine.State != LinkState.Connected)
        {
            StatusLine.Text = Problem("offline");
            return;
        }
        if (_engine.Paused)
        {
            StatusLine.Text = Loc.T("Muse está en pausa. Reanúdalo para enviar la foto de la pantalla.");
            return;
        }
        var text = InputBox.Text.Replace("\r\n", "\n").Replace('\r', '\n').Trim();
        var line = _talk.Say(text.Length > 0 ? text : Loc.T("Foto de la pantalla"), null, []);
        line.Note = Loc.T("Enviando la foto de la pantalla…");
        _shots[_engine.SendScreenshot(text)] = line;
        if (text.Length > 0)
        {
            InputBox.Text = "";
        }
        InputBox.Focus(FocusState.Programmatic);
    }

    private void OnScreenshotSent(int id, bool ok, string problem)
    {
        if (!_shots.Remove(id, out var line))
        {
            return;
        }
        line.Note = ok ? "" : problem switch
        {
            "paused" => Loc.T("Muse está en pausa. Reanúdalo para enviar la foto de la pantalla."),
            "capture" => Loc.T("No se pudo hacer la foto de la pantalla. Prueba otra vez."),
            // La ventana elegida en Configuración: nunca se manda la pantalla entera en su lugar.
            "window_gone" => Loc.T("La ventana elegida para la foto ya no está abierta, así que no se envió ninguna foto. Ábrela o elige otra en Configuración."),
            "window_ambiguous" => Loc.T("Hay varias ventanas iguales a la elegida para la foto, así que no se envió ninguna. Cierra las que sobren o elige otra en Configuración."),
            "window_blocked" => Loc.T("La ventana elegida para la foto está protegida (app excluida o gestor de contraseñas), así que no se envió ninguna foto."),
            "window_minimized" => Loc.T("La ventana elegida para la foto está minimizada, así que no se envió ninguna foto. Restáurala y prueba otra vez."),
            "window_elevated" => Loc.T("La ventana elegida para la foto se ejecuta como administrador, así que no se puede fotografiar ni se envió ninguna foto. Elige otra ventana."),
            _ => Problem(problem),
        };
    }

    private bool _snipping;

    /// <summary>
    /// Abre el recorte de pantalla de Windows y deja la imagen adjunta, lista para escribir la pregunta. El globo se
    /// esconde mientras tanto, para no salir en el recorte. La imagen queda también en el portapapeles, como siempre.
    /// </summary>
    public async void Snip()
    {
        if (_snipping)
        {
            return;
        }
        _snipping = true;
        var mascot = _mascot;
        try
        {
            var before = Win32.GetClipboardSequenceNumber();
            Hide();
            if (!await Windows.System.Launcher.LaunchUriAsync(new Uri("ms-screenclip:")))
            {
                StatusLine.Text = Loc.T("Windows no pudo abrir el recorte de pantalla.");
                return;
            }
            var (seen, gone) = (false, 0);
            for (var tick = 0; tick < 450; tick++)          // hasta minuto y medio
            {
                await Task.Delay(200);
                var now = Win32.GetClipboardSequenceNumber();
                if (now != before)
                {
                    before = now;
                    await Task.Delay(150);              // Windows termina de dejar la imagen
                    var held = Clipboard.GetContent();
                    if (held.Contains(StandardDataFormats.Bitmap))
                    {
                        await TakeAsync(held);
                        break;
                    }
                }
                var clipping = Clipping();
                seen |= clipping;
                gone = clipping ? 0 : gone + 1;
                if ((seen && gone > 10) || (!seen && tick > 25))
                {
                    break;      // se cerró sin recortar, o no llegó a abrirse
                }
            }
        }
        catch (Exception problem)
        {
            NotAttached(problem);
        }
        finally
        {
            _snipping = false;
            if (!_closeForReal)
            {
                Open(mascot);
            }
        }
    }

    /// <summary>Si lo que el dueño tiene delante es el recorte de pantalla de Windows.</summary>
    private static bool Clipping()
    {
        try
        {
            Win32.GetWindowThreadProcessId(Win32.GetForegroundWindow(), out var process);
            using var front = System.Diagnostics.Process.GetProcessById((int)process);
            return front.ProcessName.ToLowerInvariant() is "screenclippinghost" or "snippingtool" or "screensketch";
        }
        catch (Exception problem) when (problem is ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            return false;
        }
    }

    /// <summary>
    /// Abre el dictado por voz de Windows (Win+H) sobre la caja de texto. La voz la reconoce Windows, con el servicio
    /// de Microsoft que tenga configurado el dueño: esta app ni graba ni manda el audio.
    /// </summary>
    public async void Dictate()
    {
        InputBox.Focus(FocusState.Programmatic);
        // Si se llegó aquí con un atajo, sus teclas siguen pulsadas un instante: se espera a que se suelten.
        for (var tick = 0; tick < 30 && new[] { 0x11, 0x12, 0x10, 0x5B, 0x5C }.Any(key => Win32.GetAsyncKeyState(key) < 0); tick++)
        {
            await Task.Delay(50);
        }
        await Task.Delay(120);
        InputBox.Focus(FocusState.Programmatic);
        Win32.Press(0x5B, 0x48);        // Win+H
    }

    private async void OnAttach(object sender, RoutedEventArgs e)
    {
        try
        {
            var picker = new Microsoft.Windows.Storage.Pickers.FileOpenPicker(AppWindow.Id);
            picker.FileTypeFilter.Add("*");
            var chosen = new List<IStorageItem>();
            foreach (var one in await picker.PickMultipleFilesAsync())
            {
                chosen.Add(await StorageFile.GetFileFromPathAsync(one.Path));
            }
            await AttachAsync(chosen);
        }
        catch (Exception problem)
        {
            NotAttached(problem);
        }
        InputBox.Focus(FocusState.Programmatic);
    }

    /// <summary>
    /// Archivos que el dueño quiere enseñarle a Muse (soltados sobre la mascota, o elegidos en el Explorador):
    /// quedan adjuntos, y no se manda nada hasta que él lo mande.
    /// </summary>
    public async void Attach(IReadOnlyList<string> paths)
    {
        try
        {
            var items = new List<IStorageItem>();
            foreach (var path in paths.Where(ShowToMuse.Usable).Take(MostFiles + 1))
            {
                if (File.Exists(path)) items.Add(await StorageFile.GetFileFromPathAsync(path));
                else if (Directory.Exists(path)) items.Add(await StorageFolder.GetFolderFromPathAsync(path));
            }
            if (items.Count > 0)
            {
                await AttachAsync(items);
            }
            else
            {
                StatusLine.Text = Loc.T("No se ha podido adjuntar.");
            }
        }
        catch (Exception problem)
        {
            NotAttached(problem);
        }
        InputBox.Focus(FocusState.Programmatic);
    }

    private async void OnPaste(object sender, TextControlPasteEventArgs e)
    {
        DataPackageView held;
        try
        {
            held = Clipboard.GetContent();
            if (held.Contains(StandardDataFormats.Text) || !Holds(held))
            {
                return;             // texto: lo pega la propia caja
            }
        }
        catch (Exception)
        {
            return;
        }
        e.Handled = true;
        await TakeAsync(held);
    }

    private static bool Holds(DataPackageView held) =>
        held.Contains(StandardDataFormats.StorageItems) || held.Contains(StandardDataFormats.Bitmap);

    private void OnDragOver(object sender, DragEventArgs e)
    {
        if (Holds(e.DataView))
        {
            e.AcceptedOperation = DataPackageOperation.Copy;
            e.DragUIOverride.Caption = Loc.T("Adjuntar");
        }
    }

    private async void OnDrop(object sender, DragEventArgs e)
    {
        var waits = e.GetDeferral();
        await TakeAsync(e.DataView);
        waits.Complete();
    }

    private async Task TakeAsync(DataPackageView held)
    {
        try
        {
            if (held.Contains(StandardDataFormats.StorageItems))
            {
                await AttachAsync(await held.GetStorageItemsAsync());
            }
            else if (held.Contains(StandardDataFormats.Bitmap))
            {
                using var stream = await (await held.GetBitmapAsync()).OpenReadAsync();
                if (!await AttachPictureAsync(stream))
                {
                    StatusLine.Text = Loc.T("No se ha podido adjuntar.");
                }
            }
        }
        catch (Exception problem)
        {
            NotAttached(problem);
        }
    }

    private void NotAttached(Exception problem)
    {
        Paths.LogAppNote($"quick chat: could not attach: {problem.GetType().Name} 0x{problem.HResult:X8}");
        StatusLine.Text = Loc.T("No se ha podido adjuntar.");
    }

    /// <summary>La primera imagen viaja como imagen; lo demás, como la ruta de un archivo de este PC.</summary>
    private async Task AttachAsync(IReadOnlyList<IStorageItem> items)
    {
        var tooMany = false;
        foreach (var item in items)
        {
            if (_picture is null && item is StorageFile file && ChatPicture.Types.Contains(file.FileType.ToLowerInvariant()))
            {
                using var stream = await file.OpenReadAsync();
                if (await AttachPictureAsync(stream))
                {
                    continue;
                }
            }
            if (item.Path.Length == 0 || _files.Contains(item.Path))
            {
                continue;
            }
            if (_files.Count < MostFiles)
            {
                _files.Add(item.Path);
            }
            else
            {
                tooMany = true;
            }
        }
        ShowAttached();
        if (tooMany)
        {
            StatusLine.Text = Loc.T("Solo caben {0} archivos en cada mensaje.", MostFiles);
        }
    }

    private async Task<bool> AttachPictureAsync(IRandomAccessStream stream)
    {
        try
        {
            if (await ChatPicture.ReadyAsync(stream) is not { } ready)
            {
                return false;
            }
            _picture = ready;
            ShowAttached();
            return true;
        }
        catch (Exception problem)       // Windows no sabe abrirla
        {
            Paths.LogAppNote($"quick chat: a picture could not be opened: {problem.GetType().Name}");
            return false;
        }
    }

    private void OnDetach(object sender, RoutedEventArgs e)
    {
        Detach();
        InputBox.Focus(FocusState.Programmatic);
    }

    private void Detach()
    {
        _picture = null;
        _files.Clear();
        ShowAttached();
    }

    private void ShowAttached()
    {
        AttachedRow.Visibility = _picture is null && _files.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
        AttachedPicture.Source = Drawn(_picture);
        AttachedPicture.Visibility = _picture is null ? Visibility.Collapsed : Visibility.Visible;
        AttachedFiles.Text = _files.Count == 0 ? Loc.T("Imagen") : QuickTalk.Names(_files);
        if (Showing)
        {
            DispatcherQueue.TryEnqueue(Fit);
        }
    }

    // --- Lo que manda Muse ---

    /// <summary>La imagen de un enlace abre el enlace; las demás se ven en grande en el chat completo.</summary>
    public static string PictureName(string url) => url.Length > 0 ? OpenName : Loc.T("Abrir el chat completo");

    public static string OpenName => Loc.T("Abrir");

    public static string PreviewName => Loc.T("Ver vista previa");

    /// <summary>Una imagen para enseñarla. Al terminar de abrirse cambia el alto de la conversación, y el globo crece solo.</summary>
    public static ImageSource? Drawn(byte[]? picture)
    {
        if (picture is not { Length: > 0 })
        {
            return null;
        }
        var image = new BitmapImage { DecodePixelType = DecodePixelType.Logical, DecodePixelWidth = 280 };
        _ = LoadAsync();
        return image;

        async Task LoadAsync()
        {
            try
            {
                using var stream = new InMemoryRandomAccessStream();
                using (var writer = new DataWriter(stream.GetOutputStreamAt(0)))
                {
                    writer.WriteBytes(picture);
                    await writer.StoreAsync();
                }
                stream.Seek(0);
                await image.SetSourceAsync(stream);
            }
            catch (Exception problem)
            {
                Paths.LogAppNote($"quick chat: a picture could not be shown: {problem.GetType().Name}");
            }
        }
    }

    private void OnOption(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is string option)
        {
            Say(option, null, []);
        }
    }

    private void OnPicture(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is TalkLine { HasUrl: true })
        {
            OnOpenLink(sender, e);
        }
        else
        {
            OnWhole(sender, e);
        }
    }

    private void OnOpenLink(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is TalkLine line && Uri.TryCreate(line.Url, UriKind.Absolute, out var target)
            && target.Scheme is "http" or "https")
        {
            try
            {
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(target.AbsoluteUri) { UseShellExecute = true });
            }
            catch (Exception problem)
            {
                Paths.LogAppNote($"quick chat: could not open a link: {problem.GetType().Name}");
            }
        }
    }

    private void OnPreview(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.Tag is TalkLine line)
        {
            line.Previewed = true;
            _previews[_engine.Preview(line.Url)] = line;
        }
    }

    private void OnPreviewed(int id, string title, byte[]? picture)
    {
        if (!_previews.Remove(id, out var line))
        {
            return;
        }
        if (title.Length == 0 && picture is not { Length: > 0 })
        {
            line.Note = Loc.T("Esa página no da vista previa.");
            return;
        }
        if (title.Length > 0)
        {
            (line.Detail, line.Card) = (line.Card, title);
        }
        line.Picture = picture;
    }
}

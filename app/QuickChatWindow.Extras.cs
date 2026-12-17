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
    private readonly List<string> _files = [];
    private byte[]? _picture;

    // --- Adjuntar ---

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

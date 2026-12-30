using Microsoft.UI.Text;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;

namespace MuseWindows.Views;

public sealed partial class HomeView : UserControl
{
    private EngineClient _engine = null!;
    private static readonly (string Command, string Glyph)[] Summary =
    [
        ("system.run", "\uE756"), ("file.write", "\uE70F"),
        ("screen.capture", "\uE7F4"), ("screen.input", "\uE962"),
    ];

    public event Action<string>? PageRequested;
    public event Action<string>? ProfileRequested;
    public event Action? ReviewRequested;

    public HomeView()
    {
        InitializeComponent();
        Loc.Apply(Content);
    }

    public void Initialize(EngineClient engine)
    {
        _engine = engine;
        engine.StatusChanged += ShowConnection;
        engine.SetupChanged += ShowConnection;
        engine.PermissionsChanged += ShowPermissions;
        engine.ProfilesChanged += ShowPermissions;
        engine.Projects.CollectionChanged += (_, _) => ShowProjects();
        engine.Activity.CollectionChanged += (_, _) =>
        {
            if (Visibility == Visibility.Visible) ShowActivity();
        };
        RegisterPropertyChangedCallback(VisibilityProperty, (_, _) =>
        {
            if (Visibility == Visibility.Visible) ShowActivity();
        });
        ActualThemeChanged += (_, _) => Refresh();
        Loaded += (_, _) => Refresh();
        Refresh();
    }

    private void Refresh()
    {
        ShowConnection();
        ShowPermissions();
        ShowProjects();
        ShowActivity();
    }

    private void OnLayout(object sender, SizeChangedEventArgs args)
    {
        var width = args.NewSize.Width;
        var stack = width < 845;
        var compact = width < 600;
        Body.Padding = compact ? new Thickness(14) : new Thickness(32, 16, 32, 28);
        Hero.Padding = compact ? new Thickness(16) : new Thickness(28, 22, 28, 22);
        Wave.Opacity = compact ? .24 : stack ? .55 : 1;
        Hero.MaxWidth = compact ? width : Math.Max(380, width * .52);
        HeroButtons.Orientation = width < 390 ? Orientation.Vertical : Orientation.Horizontal;
        AccessColumn.Width = stack ? new GridLength(0) : new GridLength(1, GridUnitType.Star);
        Panes.ColumnSpacing = stack ? 0 : 16;
        Panes.RowSpacing = stack ? 16 : 0;
        Grid.SetColumn(AccessCard, stack ? 0 : 1);
        Grid.SetRow(AccessCard, stack ? 1 : 0);
    }

    private void Navigate(object sender, RoutedEventArgs args) =>
        PageRequested?.Invoke((string)((Button)sender).Tag);

    private void Review(object sender, RoutedEventArgs args) => ReviewRequested?.Invoke();

    public void ShowPending(int count)
    {
        Pending.Visibility = count > 0 ? Visibility.Visible : Visibility.Collapsed;
        PendingText.Text = count == 1 ? Loc.T("Comprueba los detalles antes de decidir.")
            : Loc.T("Hay {0} solicitudes pendientes.", count);
    }

    private void ShowConnection()
    {
        var paused = _engine.Paused;
        var connected = _engine.State == LinkState.Connected;
        var color = paused ? Microsoft.UI.Colors.Gold : connected
            ? Windows.UI.Color.FromArgb(255, 99, 245, 197) : Microsoft.UI.Colors.SandyBrown;
        Dot.Fill = Connection.Foreground = new SolidColorBrush(color);
        Connection.Text = _engine.StatusText.ToUpper(Loc.Culture);
        Headline.Text = paused ? Loc.T("Muse está en pausa") : Loc.T("Muse en tu PC");
        Subtitle.Text = paused ? Loc.T("Este PC rechaza las solicitudes de Muse hasta que reanudes.")
            : _engine.NeedsSetup ? Loc.T("Completa la vinculación para usar Muse en este equipo.")
            : Loc.T("Controla lo que Muse puede hacer en este equipo.");
        UpdateProfileAvailability();
    }

    private void UpdateProfileAvailability() =>
        Profile.IsEnabled = _engine.CanChangePermissions && _engine.Profiles.Count > 0;

    private void ShowProjects()
    {
        int count = _engine.Projects.Count(p => p.Access != "general");
        ProjectCount.Text = count switch
        {
            0 => Loc.T("Ver proyectos"),
            1 => Loc.T("1 proyecto con permisos propios"),
            _ => Loc.T("{0} proyectos con permisos propios", count),
        };
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(Projects, ProjectCount.Text);
    }

    private void PickProfile(object sender, RoutedEventArgs args)
    {
        var menu = new MenuFlyout();
        foreach (var profile in _engine.Profiles)
        {
            var item = new MenuFlyoutItem { Text = PermissionProfiles.Name(profile.Id) };
            if (_engine.Profile == profile.Id) item.Icon = new SymbolIcon(Symbol.Accept);
            item.Click += (_, _) => ProfileRequested?.Invoke(profile.Id);
            menu.Items.Add(item);
        }
        if (menu.Items.Count > 0) menu.ShowAt(Profile);
    }

    private Brush BrushFor(string name) => this.LinkBrush(name);

    private static Grid Row(double icon, double gap = 10)
    {
        var row = new Grid { ColumnSpacing = gap };
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(icon) });
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        return row;
    }

    private static void Add(Grid row, int column, FrameworkElement child)
    {
        child.VerticalAlignment = VerticalAlignment.Center;
        Grid.SetColumn(child, column);
        row.Children.Add(child);
    }

    private void ShowPermissions()
    {
        UpdateProfileAvailability();
        ProfileName.Text = _engine.Profiles.Count == 0 ? "—" : PermissionProfiles.Name(_engine.Profile);
        Microsoft.UI.Xaml.Automation.AutomationProperties.SetName(Profile, Loc.T("Perfil activo") + ": " + ProfileName.Text);
        Modes.Children.Clear();
        foreach (var (command, glyph) in Summary)
        {
            var (label, color) = _engine.Permissions.GetValueOrDefault(command) switch
            {
                "allow" => (Loc.T("Permitido"), "Accent"),
                "ask" => (Loc.T("Preguntar"), "Blue"),
                "deny" => (Loc.T("Bloqueado"), "Red"),
                _ => ("—", "Blue"),
            };
            var row = Row(18);
            row.MinHeight = 35;
            Add(row, 0, new FontIcon { Glyph = glyph, FontSize = 15, Opacity = .8 });
            Add(row, 1, new TextBlock { Text = PermissionProfiles.CommandName(command), FontSize = 13, TextWrapping = TextWrapping.Wrap });
            Add(row, 2, new Border
            {
                Padding = new Thickness(8, 4, 8, 4), CornerRadius = new CornerRadius(6),
                Background = BrushFor(color == "Accent" ? "Tint" : color + "Tint"),
                Child = new TextBlock { Text = label, Foreground = BrushFor(color), FontSize = 12, FontWeight = FontWeights.SemiBold },
            });
            Modes.Children.Add(row);
        }
    }

    private void ShowActivity()
    {
        Recent.Children.Clear();
        EmptyText.Visibility = _engine.Activity.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        foreach (var entry in _engine.Activity.Take(5))
        {
            var (glyph, color) = entry.Group switch
            {
                "commands" => ("\uE756", "Blue"),
                "files" => ("\uE8E5", "Violet"),
                "screen" => ("\uE7F4", "Accent"),
                _ => ("\uE9D9", "Warn"),
            };
            var row = Row(36, 12);
            row.MinHeight = 62;
            row.BorderBrush = BrushFor("Stroke");
            row.BorderThickness = new Thickness(0, Recent.Children.Count == 0 ? 0 : 1, 0, 0);
            Add(row, 0, new Border
            {
                Height = 36, CornerRadius = new CornerRadius(10),
                Background = BrushFor(color == "Accent" ? "Tint" : color + "Tint"),
                Child = new FontIcon { Glyph = glyph, FontSize = 17, Foreground = BrushFor(color) },
            });
            var lines = new StackPanel { Spacing = 3 };
            lines.Children.Add(new TextBlock { Text = entry.Kind, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis });
            lines.Children.Add(new TextBlock
            {
                Text = entry.Result == "done" && entry.HasDetail ? entry.Detail : entry.Outcome,
                FontSize = 13, Opacity = .79, MaxLines = 1, TextTrimming = TextTrimming.CharacterEllipsis,
            });
            Add(row, 1, lines);
            var result = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10 };
            result.Children.Add(new TextBlock
            {
                Text = entry.When is { } when && when.LocalDateTime.Date == DateTime.Today
                    ? Loc.Time(when) : entry.When?.ToLocalTime().ToString(Loc.IsJapanese ? "M月d日" : "d MMM", Loc.Culture) ?? "",
                FontSize = 12, Opacity = .75, VerticalAlignment = VerticalAlignment.Center,
            });
            result.Children.Add(new FontIcon { Glyph = entry.OutcomeGlyph, FontSize = 14,
                Foreground = BrushFor(entry.Result == "done" ? "Accent" : "Red") });
            ToolTipService.SetToolTip(result, entry.TimeText + " · " + entry.Outcome);
            Add(row, 2, result);
            Recent.Children.Add(row);
        }
    }
}

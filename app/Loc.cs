using System.Globalization;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using MuseWindows.Controls;

namespace MuseWindows;

/// <summary>
/// El idioma de la app. Los textos se escriben en español, en las pantallas y
/// en el código, y <see cref="Strings.English"/> guarda su traducción: en inglés
/// se busca cada texto ahí y, si falta, se deja el español.
/// El idioma se elige al arrancar; cambiarlo reinicia la app.
/// </summary>
public static class Loc
{
    public const string Auto = "auto", Spanish = "es", English = "en", Japanese = "ja";

    /// <summary>"es" o "en": el idioma en uso desde que arrancó la app.</summary>
    public static string Language { get; private set; } = Spanish;

    public static bool IsEnglish => Language == English;

    public static bool IsJapanese => Language == Japanese;

    /// <summary>Para fechas y horas: el orden y los nombres del idioma en uso.</summary>
    public static CultureInfo Culture { get; private set; } = CultureInfo.GetCultureInfo("es-MX");

    /// <summary>setting: "auto" (el idioma de Windows), "es", "en" o "ja".</summary>
    public static void Use(string setting)
    {
        Language = setting switch
        {
            Spanish or English or Japanese => setting,
            _ => CultureInfo.CurrentUICulture.TwoLetterISOLanguageName switch
            {
                Spanish => Spanish,
                Japanese => Japanese,
                _ => English,
            },
        };
        Culture = CultureInfo.GetCultureInfo(IsJapanese ? "ja-JP" : IsEnglish ? "en-US" : "es-MX");
    }

    /// <summary>El texto en el idioma en uso.</summary>
    public static string T(string spanish)
    {
        if (IsJapanese && Strings.Japanese.TryGetValue(spanish, out var japanese))
        {
            return japanese;
        }
        return IsEnglish && Strings.English.TryGetValue(spanish, out var english) ? english : spanish;
    }

    /// <summary>Un texto con huecos ({0}, {1}…) en el idioma en uso.</summary>
    public static string T(string spanish, params object[] values) => string.Format(Culture, T(spanish), values);

    /// <summary>Día y hora como se escriben en el idioma en uso, con reloj de 12 horas: «9 dic, 6:36 p. m.» o «Dec 9, 6:36 PM».</summary>
    public static string DayAndTime(DateTimeOffset when)
    {
        var local = when.ToLocalTime();
        var sameYear = local.Year == DateTimeOffset.Now.Year;
        var format = IsJapanese
            ? (sameYear ? "M月d日 H:mm" : "yyyy年M月d日 H:mm")
            : IsEnglish
                ? (sameYear ? "MMM d, h:mm tt" : "MMM d, yyyy, h:mm tt")
                : (sameYear ? "d MMM, h:mm tt" : "d MMM yyyy, h:mm tt");
        return local.ToString(format, Culture);
    }

    /// <summary>La hora sola, con reloj de 12 horas: «6:36 p. m.» o «6:36 PM».</summary>
    public static string Time(DateTimeOffset when) => when.ToLocalTime().ToString(IsJapanese ? "H:mm" : "h:mm tt", Culture);

    /// <summary>
    /// Traduce los textos fijos de una pantalla recién creada. En español no hace nada.
    /// Solo toca los textos que conoce: lo que venga de datos se queda como está.
    /// </summary>
    public static void Apply(object? root)
    {
        if (Language == Spanish || root is null)
        {
            return;
        }
        if (root is DependencyObject element && AutomationProperties.GetName(element) is { Length: > 0 } name)
        {
            AutomationProperties.SetName(element, T(name));
        }
        if (root is DependencyObject tipped && ToolTipService.GetToolTip(tipped) is string tip && tip.Length > 0)
        {
            ToolTipService.SetToolTip(tipped, T(tip));
        }
        switch (root)
        {
            case TextBlock text:
                if (text.Inlines.Count <= 1)
                {
                    text.Text = T(text.Text);
                }
                break;
            case PermissionCard card:
                card.Header = T(card.Header);
                card.Description = T(card.Description);
                card.AskHeader = T(card.AskHeader);
                card.AskDescription = T(card.AskDescription);
                break;
            case SettingCard card:
                card.Header = T(card.Header);
                card.Description = T(card.Description);
                Apply(card.ActionContent);
                break;
            case NavigationView navigation:
                foreach (var item in navigation.MenuItems.Concat(navigation.FooterMenuItems))
                {
                    Apply(item);
                }
                Apply(navigation.Content);
                break;
            case InfoBar bar:
                bar.Title = T(bar.Title);
                bar.Message = T(bar.Message);
                Apply(bar.ActionButton);
                Apply(bar.Content);
                break;
            case ToggleSwitch toggle:
                toggle.OnContent = Translated(toggle.OnContent);
                toggle.OffContent = Translated(toggle.OffContent);
                toggle.Header = Translated(toggle.Header);
                break;
            case Expander expander:
                expander.Header = Translated(expander.Header);
                Apply(expander.Content);
                break;
            case TextBox text:
                text.PlaceholderText = T(text.PlaceholderText);
                break;
            case PasswordBox box:
                box.PlaceholderText = T(box.PlaceholderText);
                break;
            case AutoSuggestBox search:
                search.PlaceholderText = T(search.PlaceholderText);
                break;
            case CalendarDatePicker picker:
                picker.PlaceholderText = T(picker.PlaceholderText);
                break;
            case ComboBox combo:
                combo.PlaceholderText = T(combo.PlaceholderText);
                foreach (var item in combo.Items)
                {
                    Apply(item);
                }
                break;
            case ItemsControl:
                break;      // sus filas salen de datos
            case ContentControl control:
                control.Content = Translated(control.Content);
                break;
            case UserControl user:
                Apply(user.Content);
                break;
            case Border border:
                Apply(border.Child);
                break;
            case Panel panel:
                foreach (var child in panel.Children)
                {
                    Apply(child);
                }
                break;
        }
    }

    /// <summary>Un contenido que puede ser un texto o más controles.</summary>
    private static object? Translated(object? content)
    {
        if (content is string text)
        {
            return T(text);
        }
        Apply(content);
        return content;
    }
}

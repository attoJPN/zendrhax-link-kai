namespace MuseWindows;

/// <summary>
/// Los atajos de teclado que valen desde cualquier programa: abrir el chat rápido, recortar un trozo de pantalla
/// para preguntarle a Muse por él, dictarle con la voz y abrir o cerrar «Solo actuar». Se escriben «ctrl+alt+m»;
/// vacío es apagado.
/// </summary>
public static class HotKeys
{
    public const int Quick = 1, Snip = 2, Voice = 3, Act = 4;

    /// <summary>Los que Windows no dejó poner la última vez: otro programa ya usa esa combinación.</summary>
    public static readonly HashSet<int> Taken = [];

    /// <summary>Lo que se ofrece en Configuración. Combinaciones con dos teclas de control, para no pisar las de los programas.</summary>
    public static readonly string[] Choices =
    [
        "", "ctrl+alt+m", "ctrl+alt+space", "ctrl+shift+space", "alt+shift+m", "ctrl+alt+r", "ctrl+alt+d", "ctrl+alt+z", "ctrl+alt+f9",
    ];

    /// <summary>Lo que entiende Windows (teclas de control y tecla); null si no es una combinación válida.</summary>
    public static (uint Modifiers, uint Key)? Parse(string? keys)
    {
        if (string.IsNullOrWhiteSpace(keys)) return null;
        uint modifiers = 0, key = 0;
        foreach (var part in keys.ToLowerInvariant().Split('+', StringSplitOptions.TrimEntries))
        {
            switch (part)
            {
                case "alt": modifiers |= 0x1; break;
                case "ctrl": modifiers |= 0x2; break;
                case "shift": modifiers |= 0x4; break;
                case "win": modifiers |= 0x8; break;
                case "space" when key == 0: key = 0x20; break;
                case { Length: 1 } when key == 0 && char.IsAsciiLetterOrDigit(part[0]): key = char.ToUpperInvariant(part[0]); break;
                case { Length: 2 or 3 } when key == 0 && part[0] == 'f' && int.TryParse(part[1..], out var number) && number is >= 1 and <= 12:
                    key = (uint)(0x70 + number - 1);
                    break;
                default: return null;
            }
        }
        return modifiers != 0 && key != 0 ? (modifiers, key) : null;
    }

    /// <summary>Como se le enseña al dueño: «Ctrl + Alt + M».</summary>
    public static string Label(string? keys) => Parse(keys) is null ? "" : string.Join(" + ",
        keys!.ToLowerInvariant().Split('+', StringSplitOptions.TrimEntries).Select(part => part switch
        {
            "ctrl" => "Ctrl", "alt" => "Alt", "shift" => Loc.T("Mayús"), "win" => "Win", "space" => Loc.T("Espacio"),
            _ => part.ToUpperInvariant(),
        }));
}

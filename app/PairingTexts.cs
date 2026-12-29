namespace MuseWindows;

/// <summary>Lo que la app dice cuando la vinculación no puede coger el Bluetooth (<c>pair_assistant.py</c>).</summary>
internal static class PairingTexts
{
    /// <summary>Otro programa tenía cogido el Bluetooth y Windows no dejó prestarlo.</summary>
    /// <param name="programs">Sus nombres, separados por comas. Vacío si es una pieza de Windows, que no se cierra a mano.</param>
    public static string Blocked(string programs) => programs.Trim().Length > 0
        ? Loc.T("El Bluetooth lo está usando otro programa: {0}. Ciérralo del todo (mira también los iconos junto al reloj) y vuelve a intentarlo. Al terminar puedes abrirlo otra vez.", programs.Trim())
        : Loc.T("Algo de este PC está usando el Bluetooth y Windows no deja prestarlo. Cierra del todo Steam, los juegos y los programas de mandos o auriculares, y vuelve a intentarlo. Si sigue igual, reinicia el PC.");
}

namespace MuseWindows;

/// <summary>
/// La parte pública de la clave que firma las actualizaciones (installer\signing-key.ps1). La app solo
/// instala un instalador cuya firma se comprueba con ella. Cambiarla deja de aceptar las versiones
/// firmadas con la anterior: solo se cambia si la clave se pierde o se roba.
/// </summary>
internal static class UpdateKey
{
    public const string Public = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE/qW9g8v1pF2O2olKg0j+IddZkRKPj6uzSlTyN8v6DKYBUKz/lHCqjxW8rAU8smFoPy6XSpxqwKFyHL64YjvHCA==";
}

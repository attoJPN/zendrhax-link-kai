namespace MuseWindows;

/// <summary>
/// La parte pública de la clave que firma las actualizaciones (installer\signing-key.ps1). La app solo
/// instala un instalador cuya firma se comprueba con ella. Cambiarla deja de aceptar las versiones
/// firmadas con la anterior: solo se cambia si la clave se pierde o se roba.
/// </summary>
internal static class UpdateKey
{
    public const string Public = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEASeuRi3XjLVATs2jP4m/oB25b6J5frcLpEeS5YIHNj/oP4X++qaO5E4SW/Nc6l0vOFz2N6Qg5AsFJz4sI3t2EA==";
}

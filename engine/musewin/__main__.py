"""Línea de comandos del motor: ``python -m musewin <comando>``."""

from __future__ import annotations

import argparse
import getpass
import logging
import sys

import musewin  # noqa: F401  (instala las sustituciones para Windows)
from musewin import _bootstrap, bt_name

from musegadget import config, identity


def _token_state() -> str:
    try:
        return config.sdk_token_fingerprint(config.sdk_token())
    except ValueError:
        return "no válido"


def cmd_info(_args: argparse.Namespace) -> int:
    ident = identity.load_or_create()
    paired = config.load_json(config.PAIRING_FILE) is not None
    advertised = bt_name.advertised_name()
    print(f"Carpeta de estado:   {config.state_dir()}")
    print(f"Nombre esperado:     {ident.ble_name}")
    print(f"Nombre que anuncia:  {advertised or 'desconocido'}"
          f"{'' if advertised == ident.ble_name else '  (no coincide)'}")
    print(f"Id del dispositivo:  {ident.node_id}")
    print(f"Emparejado:          {'sí' if paired else 'no'}")
    print(f"Token SDK:           {_token_state()}")
    return 0


def cmd_token(_args: argparse.Namespace) -> int:
    from musewin import first_setup

    token = getpass.getpass("Pega el token SDK (no se muestra) y pulsa Intro: ").strip()
    problem = first_setup.save_token(token)
    if problem == first_setup.NOT_A_TOKEN:
        print("El token no es válido; cópialo de nuevo desde gadgets.muse.ai.")
        return 1
    if problem is not None:
        print("No se pudo guardar el token en la carpeta de estado.")
        return 1
    print(f"Token guardado ({config.sdk_token_fingerprint(token)}).")
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    try:
        _bootstrap.use_windows_bluetooth()
    except ImportError as err:
        print(f"Faltan dependencias de Bluetooth ({err.name}). Instala engine/requirements.txt.")
        return 1
    from musegadget.pair import PairOutcome, pair

    def on_open(window) -> None:
        advertised = bt_name.advertised_name()
        if advertised != window.ble_name:
            print(f"Aviso: Windows anuncia el nombre '{advertised}', no '{window.ble_name}'.")
            print("       Si la app de Muse no lo encuentra, hay que cambiar el nombre de la radio")
            print("       Bluetooth (engine/tools/set-bt-name.ps1, como administrador).")
        if not window.has_sdk_token:
            print("Aviso: no hay token SDK guardado (python -m musewin token).")
        print(f"Configuración abierta durante {window.timeout_s // 60} minutos.")
        print("En la app de Muse del móvil: Ajustes > Dispositivos > Añadir dispositivo")
        print(f"y elige {window.ble_name}. Ctrl+C para cancelar.")

    result = pair(on_open=on_open, force=args.force, timeout_s=args.timeout)
    from musewin import ble_server_win

    if ble_server_win.last_failure == "advertising_aborted":
        print(_ADVERTISING_ABORTED)
        return 1
    messages = {
        PairOutcome.PAIRED: "Emparejado.",
        PairOutcome.ALREADY_PAIRED: "Ya está emparejado. Usa --force para emparejar de nuevo.",
        PairOutcome.INVALID_SDK_TOKEN: f"No se puede emparejar: {result.sdk_token_problem}.",
        PairOutcome.WINDOW_CLOSED: "La configuración se cerró sin emparejar.",
    }
    print(messages[result.outcome])
    return 0 if result.outcome is PairOutcome.PAIRED else 1


_ADVERTISING_ABORTED = (
    "Windows abortó el anuncio Bluetooth: el adaptador no respondió.\n"
    "El móvil no puede ver este equipo hasta que eso se resuelva\n"
    "(reiniciar o actualizar el controlador Bluetooth, u otro adaptador)."
)


def cmd_check(_args: argparse.Namespace) -> int:
    try:
        from musewin import ble_server_win
    except ImportError as err:
        print(f"Faltan dependencias de Bluetooth ({err.name}). Instala engine/requirements.txt.")
        return 1
    import asyncio

    status = asyncio.run(ble_server_win.advertising_status())
    print(f"Anuncio Bluetooth: {status}")
    if status == "STARTED":
        print("El adaptador anuncia bien; se puede emparejar.")
        return 0
    print(_ADVERTISING_ABORTED if status == "ABORTED" else "El adaptador no llegó a anunciar.")
    return 1


def cmd_run(_args: argparse.Namespace) -> int:
    if config.load_json(config.PAIRING_FILE) is None:
        print("Este equipo no está emparejado. Ver \"Emparejado\" en docs/TECNICO.md.")
        return 1
    from musewin import service_win

    print("Conectando con Muse. Cada comando pedirá permiso en pantalla. Ctrl+C para salir.")
    return service_win.run()


def cmd_serve(_args: argparse.Namespace) -> int:
    from musewin import service_win

    return service_win.run(app=True)


def cmd_unpair(_args: argparse.Namespace) -> int:
    config.forget_owner()
    print("Emparejado eliminado de este equipo. Quita también el dispositivo en la app de Muse.")
    return 0


def cmd_unseal(_args: argparse.Namespace) -> int:
    """Lo llama el desinstalador: las carpetas del dueño no se quedan con las marcas del modo aislado."""
    from musewin import isolation, own_files
    print(f"Marcas del modo aislado quitadas: {isolation.clear(own_files.data_folder())}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="musewin", description="Motor de Zendrhax Link")
    parser.add_argument("-v", "--verbose", action="store_true", help="muestra el registro detallado")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="identidad y estado del emparejado").set_defaults(run=cmd_info)
    commands.add_parser("token", help="guarda el token SDK").set_defaults(run=cmd_token)
    commands.add_parser("check", help="prueba si el adaptador puede anunciar").set_defaults(run=cmd_check)
    commands.add_parser("unseal", help="quita las marcas del modo aislado").set_defaults(run=cmd_unseal)
    pair_parser = commands.add_parser("pair", help="empareja con la app de Muse por Bluetooth")
    pair_parser.add_argument("--force", action="store_true", help="empareja aunque ya lo esté")
    pair_parser.add_argument("--timeout", type=int, default=600, help="segundos que dura la configuración")
    pair_parser.set_defaults(run=cmd_pair)
    commands.add_parser("run", help="conecta con Muse y atiende sus comandos").set_defaults(run=cmd_run)
    commands.add_parser("serve", help="como run, para la app: habla en JSON por la entrada y salida"
                        ).set_defaults(run=cmd_serve)
    commands.add_parser("unpair", help="olvida el emparejado").set_defaults(run=cmd_unpair)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(name)s: %(message)s",
    )
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())

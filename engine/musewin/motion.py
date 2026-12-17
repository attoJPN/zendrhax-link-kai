"""Qué se mueve en una ventana, dicho con palabras.

En un juego o una página dibujada, Muse no ve nada entre una foto y la siguiente: no sabe si algo se mueve, hacia
dónde ni a qué velocidad. Aquí se miran varias imágenes pequeñas de la ventana, tomadas en menos de un segundo, y
se cuenta en texto. Las imágenes viven en la memoria lo que dura la cuenta: no se guardan ni salen del PC.

Cómo se sabe qué se movió:

1. El fondo es, en cada punto, el valor central de todas las imágenes. Lo que se aparta de él en una, estaba ahí
   en ese momento. Con eso sale el recorrido de lo que se mueve deprisa.
2. Algo lento se tapa a sí mismo y en el fondo queda su sombra. Entonces se busca cuánto hay que correr la primera
   imagen para que se parezca a la última.
3. Si cambia casi todo, se busca lo mismo para la imagen entera: un juego que avanza, una página que baja.

Es una ayuda, no un ojo: dos cosas muy juntas salen como una, y algo que solo cambia de dibujo en su sitio no se
distingue de un vídeo.
"""

from __future__ import annotations

from dataclasses import dataclass

EDGE = 320              # lado mayor de las imágenes que se comparan
SHOTS = 7
EVERY_S = 0.13
DIFFERENT = 28          # lo que tiene que variar un color, de 0 a 255
TILE = 3                # los puntos que cambian se juntan en cuadros de este lado
MOST_PLACES = 6         # de lo que se mueve, lo mayor
WHOLE = 0.45            # si cambia esta parte de la ventana, es la imagen entera
SLOW = 0.7              # cuánto baja lo que cambia a mitad de camino cuando algo lento se tapa a sí mismo


@dataclass(frozen=True)
class Shot:
    """Una imagen pequeña de la ventana (BGRA, de arriba abajo) y cuándo se tomó."""

    data: bytes
    width: int
    height: int
    at: float


@dataclass
class Blob:
    left: int
    top: int
    right: int          # sin incluir
    bottom: int
    cells: int
    sum_x: int
    sum_y: int
    members: frozenset = frozenset()

    @property
    def x(self) -> float:
        return self.sum_x / self.cells

    @property
    def y(self) -> float:
        return self.sum_y / self.cells


@dataclass(frozen=True)
class Move:
    """Algo que se mueve o cambia. En puntos de las imágenes pequeñas y segundos."""

    kind: str                           # moves, back_and_forth, changes, changed_once
    box: tuple[int, int, int, int]      # dónde está ahora: izquierda, arriba, ancho, alto
    start: tuple[float, float] = (0, 0)
    end: tuple[float, float] = (0, 0)
    speed: tuple[float, float] = (0, 0)
    color: str = ""
    gone: bool = False                  # ya no estaba en las últimas imágenes


@dataclass(frozen=True)
class Seen:
    seconds: float
    moves: tuple[Move, ...] = ()
    whole: bool = False                 # cambia casi toda la imagen
    shift: tuple[float, float] | None = None        # y toda a la vez, a esta velocidad


def look(shots: list[Shot]) -> Seen | None:
    """Qué se mueve en esas imágenes. None si no se pueden comparar."""
    if len(shots) < 4 or any((s.width, s.height) != (shots[0].width, shots[0].height)
                             or len(s.data) != s.width * s.height * 4 for s in shots):
        return None
    width, height = shots[0].width, shots[0].height
    seconds = shots[-1].at - shots[0].at
    if seconds <= 0:
        return None
    masks = _differences(shots, width, height)
    if not any(masks):
        return Seen(seconds)
    ever = set().union(*masks)
    if len(ever) >= WHOLE * width * height:
        return Seen(seconds, whole=True, shift=_whole_shift(shots, width, height))
    regions = [region for region in _blobs(ever, width) if region.cells >= 2]
    moves: list[tuple[int, Move]] = []
    # Lo lento primero: se tapa a sí mismo, y sus bordes parecerían cosas sueltas.
    slow, rest = _slow_ones(shots, masks, regions, width)
    moves += slow
    # Lo demás se sigue por toda la ventana: algo rápido deja huellas separadas.
    taken = {cell for region in rest for cell in region.members}
    tracks = [(track, path) for track in _tracks([_blobs(mask & taken, width) for mask in masks])
              if (path := _path(shots, track, width)) is not None]
    walked = set()
    for track, path in tracks:
        moves.append((max(blob.cells for _, blob in track), path))
        walked |= {cell for _, blob in track for cell in blob.members}
    for region in rest:
        if len(region.members & walked) < 0.5 * region.cells:
            moves.append((region.cells, _in_place([mask & region.members for mask in masks], region)))
    moves.sort(key=lambda found: (found[1].kind not in ("moves", "back_and_forth"), -found[0]))
    return Seen(seconds, tuple(move for _, move in moves[:MOST_PLACES]))


def _differences(shots: list[Shot], width: int, height: int) -> list[set[int]]:
    """En cada imagen, los puntos que no son el fondo."""
    masks: list[set[int]] = [set() for _ in shots]
    middle, row_bytes = len(shots) // 2, width * 4
    for y in range(height):
        rows = [shot.data[y * row_bytes:(y + 1) * row_bytes] for shot in shots]
        if all(row == rows[0] for row in rows):
            continue
        for plane in range(3):
            for x, values in enumerate(zip(*(row[plane::4] for row in rows))):
                if max(values) - min(values) > DIFFERENT:
                    ground = sorted(values)[middle]
                    for mask, value in zip(masks, values):
                        if value - ground > DIFFERENT or ground - value > DIFFERENT:
                            mask.add(y * width + x)
    return masks


def _blobs(cells: set[int], width: int) -> list[Blob]:
    """Los puntos juntados en manchas: cada una, lo que se toca o casi."""
    tiles: dict[tuple[int, int], list[int]] = {}
    for cell in cells:
        tiles.setdefault((cell % width // TILE, cell // width // TILE), []).append(cell)
    found = []
    while tiles:
        waiting, members = [next(iter(tiles))], []
        members += tiles.pop(waiting[0])
        while waiting:
            across, down = waiting.pop()
            for near in ((across + dx, down + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if near in tiles:
                    members += tiles.pop(near)
                    waiting.append(near)
        xs, ys = [cell % width for cell in members], [cell // width for cell in members]
        found.append(Blob(min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(members), sum(xs), sum(ys),
                          frozenset(members)))
    return sorted(found, key=lambda blob: -blob.cells)


def _slow_ones(shots: list[Shot], masks: list[set[int]], regions: list[Blob],
               width: int) -> tuple[list[tuple[int, Move]], list[Blob]]:
    """Lo que se mueve sin salir de su propia huella, y las manchas que quedan por explicar."""
    candidates, rest = [], []
    for region in regions:
        areas = [len(mask & region.members) for mask in masks]
        ends = max(areas[0], areas[-1])
        shift = None
        if min(areas[0], areas[-1]) > 0.3 * ends and min(areas[1:-1]) < SLOW * ends:
            shift = _slow(shots, region, width)
        if shift is None:
            rest.append(region)
        else:
            candidates.append((region, shift))
    found = []
    while candidates:
        region, shift = candidates.pop(0)
        # De algo liso solo cambian los dos bordes: si se corren lo mismo y entre ellos no hay más que un color, es uno.
        for other, other_shift in candidates:
            if abs(shift[0] - other_shift[0]) <= 2 and abs(shift[1] - other_shift[1]) <= 2 and _one_thing(shots[-1], region, other, width):
                candidates.remove((other, other_shift))
                region = Blob(min(region.left, other.left), min(region.top, other.top), max(region.right, other.right),
                              max(region.bottom, other.bottom), region.cells + other.cells, 0, 0, region.members | other.members)
                break
        found.append((region.cells, _slow_move(shots, region, shift, width)))
    return found, rest


def _one_thing(shot: Shot, one: Blob, other: Blob, width: int) -> bool:
    """Si dos manchas son los dos bordes de una misma cosa lisa."""
    beside = min(one.bottom, other.bottom) - max(one.top, other.top)
    above = min(one.right, other.right) - max(one.left, other.left)
    if beside >= 0.6 * max(one.bottom - one.top, other.bottom - other.top):
        left, right = sorted((one, other), key=lambda blob: blob.left)
        y = (max(one.top, other.top) + min(one.bottom, other.bottom)) // 2
        between = [y * width + x for x in range(left.right + 1, right.left - 1)]
    elif above >= 0.6 * max(one.right - one.left, other.right - other.left):
        top, bottom = sorted((one, other), key=lambda blob: blob.top)
        x = (max(one.left, other.left) + min(one.right, other.right)) // 2
        between = [y * width + x for y in range(top.bottom + 1, bottom.top - 1)]
    else:
        return False
    if not between:
        return True
    inside = between[len(between) // 2]
    edges = [int(blob.y) * width + int(blob.x) for blob in (one, other)]
    # El del lado hacia el que va tiene ya su color; el otro, el del fondo.
    return (all(_same(shot.data, cell, shot.data, inside) for cell in between)
            and sum(_same(shot.data, cell, shot.data, inside) for cell in edges) == 1)


def _in_place(masks: list[set[int]], region: Blob) -> Move:
    shown = [bool(mask) for mask in masks]
    turns = sum(one != other for one, other in zip(shown, shown[1:]))
    return Move("changed_once" if turns == 1 else "changes",
                (region.left, region.top, region.right - region.left, region.bottom - region.top))


def _tracks(frames: list[list[Blob]]) -> list[list[tuple[int, Blob]]]:
    """Cada mancha, seguida de una imagen a la siguiente por cercanía y tamaño."""
    tracks: list[list[tuple[int, Blob]]] = []
    for when, blobs in enumerate(frames):
        free = [blob for blob in blobs if blob.cells >= 2][:12]
        for track in sorted(tracks, key=lambda one: -len(one)):
            last_when, last = track[-1]
            if when - last_when > 2 or not free:
                continue
            speed_x = speed_y = 0.0
            if len(track) > 1:
                before_when, before = track[-2]
                speed_x = (last.x - before.x) / (last_when - before_when)
                speed_y = (last.y - before.y) / (last_when - before_when)
            ahead = when - last_when
            def far(blob: Blob) -> float:
                return min(abs(blob.x - last.x - speed_x * ahead) + abs(blob.y - last.y - speed_y * ahead),
                           abs(blob.x - last.x) + abs(blob.y - last.y) + 1)
            best = min(free, key=far)
            if 0.35 < best.cells / last.cells < 2.9 and far(best) < EDGE * 0.4:
                track.append((when, best))
                free.remove(best)
        tracks += [[(when, blob)] for blob in free]
    return [track for track in tracks if len(track) >= 3]


def _path(shots: list[Shot], track: list[tuple[int, Blob]], width: int) -> Move | None:
    """El recorrido de una mancha; None si no se ha movido de su sitio."""
    first, last = track[0][1], track[-1][1]
    wide, high = last.right - last.left, last.bottom - last.top
    spread_x = max(b.x for _, b in track) - min(b.x for _, b in track)
    spread_y = max(b.y for _, b in track) - min(b.y for _, b in track)
    # Tiene que recorrer algo más que lo que le baila el centro a algo que solo cambia de dibujo.
    if max(spread_x, spread_y) < max(2.5, 0.5 * min(wide, high)):
        return None
    walked = sum(abs(b.x - a.x) + abs(b.y - a.y) for (_, a), (_, b) in zip(track, track[1:]))
    straight = abs(last.x - first.x) + abs(last.y - first.y)
    passed = shots[track[-1][0]].at - shots[track[0][0]].at
    kind = "moves"
    if straight < 0.55 * walked:
        # Va y viene, o salta de un lado a otro sin orden: eso último no es un recorrido.
        turns = sum((b.x - a.x) * (c.x - b.x) + (b.y - a.y) * (c.y - b.y) < 0
                    for (_, a), (_, b), (_, c) in zip(track, track[1:], track[2:]))
        if turns > 2:
            return None
        kind = "back_and_forth"
    # La velocidad de ahora es la del último tramo: pudo rebotar.
    since = track[max(0, len(track) - 3)]
    recent = shots[track[-1][0]].at - shots[since[0]].at
    speed = ((last.x - since[1].x) / recent, (last.y - since[1].y) / recent) if recent > 0 else (0.0, 0.0)
    steps = [(b.x - a.x, b.y - a.y) for (_, a), (_, b) in zip(track, track[1:])]
    if len(track) < 4 and passed > 0 and kind != "moves":
        return None
    if kind == "moves" and max(abs(x) + abs(y) for x, y in steps) > 4 * (straight / len(steps)) + 2:
        return None                 # a saltos desiguales: son cosas distintas que se encienden
    if kind == "moves" and passed > 0:
        speed = ((last.x - first.x) / passed, (last.y - first.y) / passed)
    return Move(kind, (last.left, last.top, wide, high), (first.x, first.y), (last.x, last.y), speed,
                _color(shots[track[-1][0]], last, width), track[-1][0] < len(shots) - 1)


def _same(one: bytes, at: int, other: bytes, where: int) -> bool:
    at, where = at * 4, where * 4
    return (abs(one[at] - other[where]) + abs(one[at + 1] - other[where + 1])
            + abs(one[at + 2] - other[where + 2])) <= DIFFERENT * 1.5


def _best_shift(old: Shot, new: Shot, cells: list[int], reach_x: int, reach_y: int) -> tuple[int, int, float, float]:
    """Cuánto hay que correr ``old`` para que explique esos puntos de ``new``: el más corto de los que más explican.

    Devuelve también qué parte explica, y cuánta explica uno cualquiera."""
    width, height = new.width, new.height
    step = max(1, (2 * max(reach_x, reach_y)) // 36)

    def explained(dx: int, dy: int, few: list[int]) -> float:
        right = inside = 0
        for cell in few:
            x, y = cell % width - dx, cell // width - dy
            if 0 <= x < width and 0 <= y < height:      # lo que entra por el borde no se puede saber
                inside += 1
                right += _same(new.data, cell, old.data, y * width + x)
        return right / inside if inside >= 0.5 * len(few) else 0.0

    few = cells[::max(1, len(cells) // 70)]
    many = cells[::max(1, len(cells) // 250)]
    coarse = sorted(((-explained(dx, dy, few), abs(dx) + abs(dy), dx, dy)
                     for dx in range(-(reach_x // step) * step, reach_x + 1, step)       # el cero siempre está
                     for dy in range(-(reach_y // step) * step, reach_y + 1, step)))
    usual, coarse = -coarse[len(coarse) // 2][0], coarse[:8]
    tried = {(dx + i, dy + j) for _, _, dx, dy in coarse for i in range(-step, step + 1) for j in range(-step, step + 1)}
    scored = [(explained(dx, dy, many), dx, dy) for dx, dy in tried]
    top = max(score for score, _, _ in scored)
    score, dx, dy = min((one for one in scored if one[0] >= top - 0.01), key=lambda one: abs(one[1]) + abs(one[2]))
    return dx, dy, score, usual


def _slow(shots: list[Shot], region: Blob, width: int) -> tuple[int, int] | None:
    """Cuánto se ha corrido lo que hay en esa mancha, o None si no es eso."""
    old, new = shots[0], shots[-1]
    cells = [cell for cell in sorted(region.members) if not _same(new.data, cell, old.data, cell)]
    if len(cells) < 4:
        return None
    reach_x, reach_y = min(region.right - region.left, EDGE // 3), min(region.bottom - region.top, EDGE // 3)
    reach_x, reach_y = max(reach_x, min(reach_y, 30)), max(reach_y, min(reach_x, 30))
    dx, dy, score, usual = _best_shift(old, new, cells, reach_x, reach_y)
    # Con un fondo con dibujo, lo que se destapa no lo explica ningún corrimiento: basta con que destaque.
    if score < 0.7 and not (score >= 0.42 and score >= 1.7 * usual):
        return None
    return (dx, dy) if max(abs(dx), abs(dy)) >= 2 else None


def _slow_move(shots: list[Shot], region: Blob, shift: tuple[int, int], width: int) -> Move:
    (dx, dy), passed = shift, shots[-1].at - shots[0].at
    wide, high = max(1, region.right - region.left - abs(dx)), max(1, region.bottom - region.top - abs(dy))
    left, top = region.left + max(0, dx), region.top + max(0, dy)
    end = (left + wide / 2, top + high / 2)
    blob = Blob(left, top, left + wide, top + high, 1, int(end[0]), int(end[1]))
    return Move("moves", (left, top, wide, high), (end[0] - dx, end[1] - dy), end, (dx / passed, dy / passed),
                _color(shots[-1], blob, width))


def _whole_shift(shots: list[Shot], width: int, height: int) -> tuple[float, float] | None:
    """A qué velocidad se mueve la imagen entera, si se mueve toda a la vez."""
    speeds = []
    for old, new in list(zip(shots, shots[1:]))[::2]:
        # Solo dicen algo los puntos con dibujo alrededor: en uno liso cualquier corrimiento vale.
        cells = [cell for cell in range(3 * width + 3, width * (height - 3) - 3, 11)
                 if not _same(new.data, cell, new.data, cell + 2) or not _same(new.data, cell, new.data, cell + 2 * width)]
        if len(cells) < 40 or new.at <= old.at:
            return None
        dx, dy, score, usual = _best_shift(old, new, cells, min(48, width // 4), min(36, height // 4))
        if score >= 0.6 and score >= usual + 0.15 and (dx or dy):
            speeds.append((dx / (new.at - old.at), dy / (new.at - old.at)))
    if len(speeds) < 2:
        return None
    middle = len(speeds) // 2
    across, down = sorted(x for x, _ in speeds)[middle], sorted(y for _, y in speeds)[middle]
    near = 0.5 * (abs(across) + abs(down)) + 8
    agree = sum(abs(x - across) + abs(y - down) <= near for x, y in speeds)
    return (across, down) if agree >= 2 else None


def _color(shot: Shot, blob: Blob, width: int) -> str:
    """El color de una mancha, con su nombre corriente: el de sus puntos, o el de su centro si no se saben."""
    x, y = int(blob.x), int(blob.y)
    spots = [cell * 4 for cell in blob.members] or [
        (b * width + a) * 4 for a in range(x - 1, x + 2) for b in range(y - 1, y + 2)
        if 0 <= a < width and 0 <= b < shot.height]
    blue, green, red = (sorted(shot.data[at + plane] for at in spots)[len(spots) // 2] for plane in range(3))
    top, low = max(red, green, blue), min(red, green, blue)
    if top < 45:
        return "black"
    if top - low < 28:
        return "white" if low > 205 else "gray"
    if top == red:
        hue = (green - blue) / (top - low) * 60 % 360
    elif top == green:
        hue = 120 + (blue - red) / (top - low) * 60
    else:
        hue = 240 + (red - green) / (top - low) * 60
    if 15 <= hue < 45 and top < 170:
        return "brown"
    return next(name for limit, name in ((15, "red"), (45, "orange"), (70, "yellow"), (165, "green"), (200, "light blue"),
                                         (255, "blue"), (290, "purple"), (340, "pink"), (361, "red")) if hue < limit)


def _direction(x: float, y: float) -> str:
    across, down = abs(x), abs(y)
    names = []
    if across >= 0.4 * down:
        names.append("right" if x > 0 else "left")
    if down >= 0.4 * across:
        names.append("down" if y > 0 else "up")
    return " and ".join(names)


def describe(seen: Seen, scale: float, aside: int = 0, down: int = 0) -> str:
    """Lo mismo, para Muse: en píxeles desde la esquina de la ventana que leyó. ``scale``: puntos por píxel."""
    def at(x: float, y: float) -> str:
        return f"({round(x / scale) + aside},{round(y / scale) + down})"

    def fast(x: float, y: float) -> str:
        return f"about {_rounded((x * x + y * y) ** 0.5 / scale)} px a second"

    watched = f"Watched for {seen.seconds:.1f} s."
    if seen.whole:
        if seen.shift is None:
            return f"{watched} Almost the whole picture changes: a scene change, a video or a camera that moves."
        return (f"{watched} The whole picture moves {_direction(*seen.shift)}, {fast(*seen.shift)}. "
                "What is drawn in it moves along, so a place you read before is no longer there.")
    if not seen.moves:
        return f"{watched} Nothing moved."
    lines = [watched]
    for move in seen.moves:
        left, top, wide, high = move.box
        size = f"{max(1, round(wide / scale))}x{max(1, round(high / scale))}"
        thing = f"Something {move.color} of {size}" if move.color else f"Something of {size}"
        if move.kind == "moves":
            lines.append(f"- {thing} moves {_direction(*move.speed)}, {fast(*move.speed)}: it was at {at(*move.start)} and "
                         + (f"was last seen at {at(*move.end)}." if move.gone else f"is at {at(*move.end)}."))
        elif move.kind == "back_and_forth":
            lines.append(f"- {thing} moves and turns back, {fast(*move.speed)}: it was at {at(*move.start)}, is at "
                         f"{at(*move.end)} and goes {_direction(*move.speed) or 'nowhere now'}.")
        else:
            what = "changed once" if move.kind == "changed_once" else "keeps changing in place (an animation, a counter, a video)"
            lines.append(f"- The area of {size} centered at {at(left + wide / 2, top + high / 2)} {what}.")
    return "\n".join(lines)


def _rounded(value: float) -> int:
    """Dos cifras: más sería fingir una precisión que no hay."""
    whole = round(value)
    digits = max(0, len(str(whole)) - 2)
    return round(whole / 10 ** digits) * 10 ** digits

# Lee lo que hay en una o varias ventanas con UI Automation: botones, casillas y
# textos, con su posición en píxeles reales de la pantalla. Lo usa screen_text.py.
#
# Sale una línea por elemento, con campos separados por tabuladores:
#   tipo, izquierda, arriba, ancho, alto, marcas, nombre, valor, identidad
# Marcas: f tiene el foco, d desactivado, c marcado, s seleccionado, x desplegado,
# p contraseña (ni su nombre ni su valor salen de aquí). La última línea es "#" y si se recortó.
# La identidad es el número que Windows le da a cada cosa: la sigue aunque se mueva.
#
# Con -Follow no lee ventanas: se queda abierto y, por cada "x,y" que le llega, dice qué hay
# en ese punto y dentro de qué está, con las mismas líneas. Así se comprueba un clic antes de darlo.
# También contesta "focus,proceso", "read,máximo,ventana,ventana..." (lo mismo que sin -Follow) y
# "address,ventana": abierto contesta en centésimas, y arrancar de nuevo cuesta más de medio segundo.
#
# Con -Page no da elementos: da el texto de la página o del documento, entero y en orden, también lo
# que hay que bajar para ver. Con -WaitMs espera a que cambie y se quede quieto (alguien está
# contestando). Sale el texto y una última línea: "#", si se recortó, cómo acabó la espera y la huella
# de lo que pone (sin contar los campos donde se escribe).
#
# Con -Watch no sale ningún texto: se queda mirando una ventana hasta que lo que pone deja de tener la
# huella -Base y lleva un rato quieto, y entonces lo dice y acaba. También acaba si muere -Parent.
#
# La lectura va en C# y no en PowerShell por tres motivos, los tres vistos en pruebas:
# - En PowerShell, $true -eq <cualquier objeto> da verdadero, y al comparar con NotSupported
#   se perdía todo lo que Windows responde con un «sí»: seleccionado, con foco, contraseña.
# - Desde PowerShell los programas clásicos (Win32, Windows Forms) salían sin tipos: ni un botón.
# - Pide la ventana entera de una vez, en lugar de elemento a elemento.
param(
    [string]$Handles = "",
    [int]$MaxElements = 300,
    [int]$MaxNodes = 20000,
    [int]$MaxMs = 5000,
    [string]$Act = "",
    [int]$TargetPid = 0,
    [switch]$Follow,
    [switch]$Page,
    [int]$WaitMs = 0,
    [switch]$Watch,
    [switch]$Address,
    [string]$Base = "",
    [int]$Parent = 0
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

Add-Type -ReferencedAssemblies UIAutomationClient, UIAutomationTypes, WindowsBase -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Automation;

namespace MuseWin
{
    public static class Reader
    {
        [DllImport("user32.dll")] private static extern bool SetProcessDpiAwarenessContext(IntPtr value);
        [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();

        // Lo que sirve para saber qué hay y dónde pulsar; los contenedores sin más se saltan.
        private static readonly HashSet<string> Wanted = new HashSet<string>((
            "Button CheckBox ComboBox Edit Hyperlink ListItem MenuItem RadioButton TabItem TreeItem Text Document " +
            "Slider SplitButton DataItem HeaderItem Image Spinner Calendar").Split(' '));
        private static readonly Regex Breaks = new Regex(@"[\t\r\n\u0085\u2028\u2029]+");

        private const int AfterFirstLookMs = 80;

        // Sin esto Windows le daría a este proceso posiciones "escaladas", no píxeles reales.
        private static bool real;
        private static void RealPixels()
        {
            if (real) return;
            real = true;
            try { if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return; } catch (EntryPointNotFoundException) { }
            SetProcessDPIAware();
        }

        private static CacheRequest Everything(TreeScope scope)
        {
            var cache = new CacheRequest { TreeScope = scope };
            foreach (var property in new[] {
                AutomationElement.NameProperty, AutomationElement.ControlTypeProperty,
                AutomationElement.BoundingRectangleProperty, AutomationElement.IsEnabledProperty,
                AutomationElement.IsOffscreenProperty, AutomationElement.HasKeyboardFocusProperty,
                AutomationElement.IsPasswordProperty, AutomationElement.RuntimeIdProperty, ValuePattern.ValueProperty, TogglePattern.ToggleStateProperty,
                SelectionItemPattern.IsSelectedProperty, ExpandCollapsePattern.ExpandCollapseStateProperty })
            {
                cache.Add(property);
            }
            return cache;
        }

        private static object Cached(AutomationElement element, AutomationProperty property)
        {
            try
            {
                var value = element.GetCachedPropertyValue(property, true);
                return ReferenceEquals(value, AutomationElement.NotSupported) ? null : value;
            }
            catch (Exception) { return null; }
        }

        private static bool Is(AutomationElement element, AutomationProperty property, bool wanted)
        {
            var value = Cached(element, property);
            return value is bool && (bool)value == wanted;
        }

        private static string Clean(object text, int limit)
        {
            if (text == null) return "";
            var flat = Breaks.Replace(text.ToString(), " ").Trim();
            return flat.Length > limit ? flat.Substring(0, limit - 1) + "\u2026" : flat;
        }

        private static string Marks(AutomationElement element, bool secret)
        {
            var marks = "";
            if (Is(element, AutomationElement.HasKeyboardFocusProperty, true)) marks += "f";
            if (Is(element, AutomationElement.IsEnabledProperty, false)) marks += "d";
            if (Equals(Cached(element, TogglePattern.ToggleStateProperty), ToggleState.On)) marks += "c";
            if (Is(element, SelectionItemPattern.IsSelectedProperty, true)) marks += "s";
            if (Equals(Cached(element, ExpandCollapsePattern.ExpandCollapseStateProperty), ExpandCollapseState.Expanded)) marks += "x";
            return secret ? marks + "p" : marks;
        }

        public static string Read(string handles, int maxElements, int maxNodes, int maxMs)
        {
            RealPixels();
            var cache = Everything(TreeScope.Subtree);
            var watch = Stopwatch.StartNew();
            int nodes = 0, count = 0;
            var cut = false;
            var lines = new StringBuilder();
            foreach (var handle in handles.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
            {
                if (nodes > 0 && watch.ElapsedMilliseconds > maxMs) { cut = true; break; }
                AutomationElement root;
                try { root = AutomationElement.FromHandle(new IntPtr(long.Parse(handle))).GetUpdatedCache(cache); }
                catch (Exception) { continue; }      // se cerró mientras tanto, o no se deja leer
                // Si el programa tardó en contestar, lo que dio ya está aquí: el límite no puede tirarlo.
                var walk = Stopwatch.StartNew();
                var frame = Cached(root, AutomationElement.BoundingRectangleProperty);
                var window = frame is Rect ? (Rect)frame : Rect.Empty;
                var pending = new Stack<AutomationElement>();
                pending.Push(root);
                while (pending.Count > 0)
                {
                    if (nodes >= maxNodes || count >= maxElements || walk.ElapsedMilliseconds > maxMs)
                    {
                        cut = true;
                        break;
                    }
                    var element = pending.Pop();
                    nodes++;
                    var secret = Is(element, AutomationElement.IsPasswordProperty, true);
                    if (Write(lines, element, window, secret)) count++;
                    if (secret) continue;            // lo que lleva dentro es la propia contraseña
                    try
                    {
                        var children = element.CachedChildren;
                        for (var index = children.Count - 1; index >= 0; index--) pending.Push(children[index]);
                    }
                    catch (InvalidOperationException) { }
                }
                if (cut) break;
            }
            return lines.Append("#\t").Append(cut ? "cut" : "whole").Append('\t').Append(nodes).Append('\n').ToString();
        }

        private const int LookEveryMs = 1000;
        private const int StillMs = 4000;            // quieto esto, después de cambiar: ya acabó de escribirse
        private const int NothingNewMs = 12000;      // sin cambiar nada en este rato: se le dice, y él decide si sigue

        // Un texto que se va juntando: lo que va en la misma línea de la pantalla, en la misma línea.
        private sealed class Sheet
        {
            public readonly StringBuilder Text = new StringBuilder();
            public readonly StringBuilder Said = new StringBuilder();    // lo mismo, sin los campos donde se escribe
            public int Nodes;
            public bool Cut;
            public Stopwatch Watch = Stopwatch.StartNew();
            public int MaxNodes, MaxMs;
            private Rect last = Rect.Empty;
            private bool lastCell;

            // La huella de lo que pone. Que el dueño escriba en la casilla no es que le hayan contestado.
            public string Mark()
            {
                using (var sha = SHA256.Create())
                    return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes((Said.Length > 0 ? Said : Text).ToString()))).Replace("-", "");
            }

            public void Add(string text, Rect box, bool cell, bool field)
            {
                if (!field) Said.Append(text).Append('\n');
                if (Text.Length > 0)
                {
                    if (!Beside(box)) Text.Append('\n');
                    else if (cell && lastCell) Text.Append(" | ");
                    else if (box.Left - last.Right > 2 && !char.IsWhiteSpace(Text[Text.Length - 1]) && !char.IsWhiteSpace(text[0])) Text.Append(' ');
                }
                Text.Append(text);
                last = box;
                lastCell = cell;
            }

            // Una negrita o un enlace a mitad de un párrafo llegan aparte: se tocan con lo de antes.
            private bool Beside(Rect box)
            {
                if (box.IsEmpty || last.IsEmpty) return false;
                var shared = Math.Min(box.Bottom, last.Bottom) - Math.Max(box.Top, last.Top);
                return shared > Math.Min(box.Height, last.Height) / 2 && box.Left <= last.Right + 24 && box.Right >= last.Left - 24;
            }
        }

        private static string Kind(AutomationElement element)
        {
            var control = Cached(element, AutomationElement.ControlTypeProperty) as ControlType;
            return control == null ? "" : control.ProgrammaticName.Replace("ControlType.", "");
        }

        private static IEnumerable<AutomationElement> Inside(AutomationElement element)
        {
            AutomationElementCollection children;
            try { children = element.CachedChildren; } catch (InvalidOperationException) { yield break; }
            foreach (AutomationElement child in children) yield return child;
        }

        private static void Documents(AutomationElement element, List<AutomationElement> found, int depth)
        {
            if (depth > 200) return;
            if (Kind(element) == "Document")
            {
                if (!Is(element, AutomationElement.IsOffscreenProperty, true)) found.Add(element);
                return;
            }
            foreach (var child in Inside(element)) Documents(child, found, depth + 1);
        }

        // Lo escrito en un documento que no lo reparte en trozos (el Bloc de notas, Word).
        private static string Written(AutomationElement element)
        {
            try
            {
                object pattern;
                if (element.TryGetCurrentPattern(TextPattern.Pattern, out pattern))
                    return ((TextPattern)pattern).DocumentRange.GetText(400000);
            }
            catch (Exception) { }
            return Cached(element, ValuePattern.ValueProperty) as string ?? "";
        }

        // True si salió algo de él o de lo que lleva dentro. De una contraseña no sale nada.
        private static bool Collect(AutomationElement element, Sheet sheet, int depth, bool field)
        {
            if (Is(element, AutomationElement.IsPasswordProperty, true)) return false;
            if (depth > 200 || ++sheet.Nodes > sheet.MaxNodes || sheet.Watch.ElapsedMilliseconds > sheet.MaxMs) { sheet.Cut = true; return false; }
            var any = false;
            var kind = Kind(element);
            field |= kind == "Edit";
            foreach (var child in Inside(element)) any |= Collect(child, sheet, depth + 1, field);
            if (any) return true;
            string text;
            if (kind == "Text" || kind == "Hyperlink" || kind == "ListItem" || kind == "DataItem" || kind == "HeaderItem" || kind == "TreeItem")
                text = Cached(element, AutomationElement.NameProperty) as string;
            else if (kind == "Document") text = Written(element);
            else if (kind == "Edit") text = Cached(element, ValuePattern.ValueProperty) as string;
            else return false;
            if (string.IsNullOrWhiteSpace(text)) return false;
            var place = Cached(element, AutomationElement.BoundingRectangleProperty);
            sheet.Add(text, place is Rect ? (Rect)place : Rect.Empty, kind == "DataItem" || kind == "HeaderItem", field);
            return true;
        }

        private static Sheet Whole(string handles, int maxNodes, int maxMs)
        {
            var cache = Everything(TreeScope.Subtree);
            var sheet = new Sheet { MaxNodes = maxNodes, MaxMs = maxMs };
            var roots = new List<AutomationElement>();
            foreach (var handle in handles.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
            {
                try { roots.Add(AutomationElement.FromHandle(new IntPtr(long.Parse(handle))).GetUpdatedCache(cache)); }
                catch (Exception) { }
            }
            if (roots.Count == 0) return null;
            sheet.Watch.Restart();       // lo que tardó el programa en darlo no cuenta: ya está aquí
            // En un navegador, la página; sus botones y su barra de direcciones no son lo que se lee.
            var pages = new List<AutomationElement>();
            foreach (var root in roots) Documents(root, pages, 0);
            foreach (var page in pages) Collect(page, sheet, 0, false);
            if (sheet.Text.Length == 0) foreach (var root in roots) Collect(root, sheet, 0, false);
            return sheet;
        }

        public static string Page(string handles, int maxNodes, int maxMs, int waitMs)
        {
            RealPixels();
            var sheet = Whole(handles, maxNodes, maxMs);
            if (sheet != null && sheet.Text.Length < 40)      // un navegador no cuenta nada hasta que alguien pregunta
            {
                Thread.Sleep(600);
                sheet = Whole(handles, maxNodes, maxMs) ?? sheet;
            }
            var state = sheet == null ? "gone" : "now";
            if (sheet != null && waitMs > 0)
            {
                var total = Stopwatch.StartNew();
                var still = Stopwatch.StartNew();
                var changed = false;
                for (state = "moving"; total.ElapsedMilliseconds < waitMs; )
                {
                    Thread.Sleep(LookEveryMs);
                    var next = Whole(handles, maxNodes, maxMs);
                    if (next == null) { state = "gone"; break; }
                    if (next.Mark() != sheet.Mark()) { changed = true; still.Restart(); }
                    sheet = next;
                    if (changed && still.ElapsedMilliseconds >= StillMs) { state = "still"; break; }
                    if (!changed && still.ElapsedMilliseconds >= NothingNewMs) { state = "same"; break; }
                }
                if (state == "moving" && !changed) state = "same";
            }
            var text = sheet == null ? "" : sheet.Text.ToString();
            return text + "\n#\t" + (sheet != null && sheet.Cut ? "cut" : "whole") + "\t" + state + "\t" + (sheet == null ? "" : sheet.Mark()) + "\n";
        }

        [DllImport("user32.dll")] private static extern bool IsWindow(IntPtr window);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr window);

        private const int WatchEveryMs = 3000;
        private const int WatchStillMs = 10000;              // quien trabaja despacio hace pausas más largas
        private const int WatchMovingMs = 30 * 60 * 1000;    // cambia sin parar (un reloj, un vídeo): se avisa igual

        private static bool Lives(int parent)
        {
            try { using (var process = Process.GetProcessById(parent)) return !process.HasExited; }
            catch (Exception) { return false; }
        }

        // Dice primero la huella de partida y después, cuando llegue, cómo acabó: still, moving o gone.
        public static void Wait(string handles, int maxNodes, int maxMs, string start, int parent, TextWriter answers)
        {
            RealPixels();
            var window = new IntPtr(long.Parse(handles.Split(',')[0]));
            var still = Stopwatch.StartNew();
            Stopwatch moving = null;
            var last = "";
            for (var looks = 0; Lives(parent); Thread.Sleep(WatchEveryMs))
            {
                if (!IsWindow(window)) { answers.Write("gone\n"); return; }
                if (IsIconic(window)) { still.Restart(); continue; }      // minimizada no cuenta lo que tiene
                var sheet = Whole(handles, maxNodes, maxMs);
                if (sheet == null || sheet.Text.Length == 0) continue;
                if (looks++ == 0) continue;                               // la primera despierta a los navegadores
                var mark = sheet.Mark();
                if (start.Length == 0) start = mark;
                if (last.Length == 0) { answers.Write("from " + start + "\n"); answers.Flush(); }
                if (mark != last) { last = mark; still.Restart(); }
                if (mark == start) { moving = null; continue; }
                if (moving == null) moving = Stopwatch.StartNew();
                if (still.ElapsedMilliseconds >= WatchStillMs) { answers.Write("still\n"); return; }
                if (moving.ElapsedMilliseconds >= WatchMovingMs) { answers.Write("moving\n"); return; }
            }
        }

        // Lo que hay ahora mismo en cada punto que se le pregunta, de dentro afuera.
        // La dirección de la pestaña de un navegador (Chrome, Edge, Brave, Opera, Vivaldi; Firefox), para saber si es
        // un gestor de contraseñas. Solo la usa el motor: a Muse no le llega. «?» si no hay barra o no se deja leer.
        public static string PageAddress(string handle)
        {
            try
            {
                var root = AutomationElement.FromHandle(new IntPtr(long.Parse(handle.Split(',')[0])));
                var bar = root.FindFirst(TreeScope.Descendants, new AndCondition(
                    new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit),
                    new OrCondition(new PropertyCondition(AutomationElement.ClassNameProperty, "OmniboxViewViews"),
                                    new PropertyCondition(AutomationElement.AutomationIdProperty, "urlbar-input"))));
                object pattern;
                if (bar == null || !bar.TryGetCurrentPattern(ValuePattern.Pattern, out pattern)) return "?";
                return "=" + ((ValuePattern)pattern).Current.Value;
            }
            catch (Exception) { return "?"; }
        }

        public static void Follow(TextReader questions, TextWriter answers, int maxNodes, int maxMs)
        {
            RealPixels();
            var cache = Everything(TreeScope.Element);
            answers.Write("#\tready\n");
            answers.Flush();
            string question;
            while ((question = questions.ReadLine()) != null)
            {
                var lines = new StringBuilder();
                var state = "seen";
                string reading = null;       // lleva ya su propia línea de cierre
                try
                {
                    var point = question.Split(',');
                    if (point[0] == "read")
                        reading = Read(string.Join(",", point, 2, point.Length - 2), int.Parse(point[1]), maxNodes, maxMs);
                    else if (point[0] == "address") lines.Append(Breaks.Replace(PageAddress(point[1]), " ")).Append('\n');
                    else if (point[0] == "focus")
                    {
                        var focus = AutomationElement.FocusedElement;
                        if (focus != null && focus.Current.ProcessId == int.Parse(point[1]) && !focus.Current.IsPassword)
                        {
                            var current = focus.GetUpdatedCache(Everything(TreeScope.Element));
                            var signature = Signature(current);
                            if (signature.Length > 0)
                                using (var hash = SHA256.Create())
                                    lines.Append(Convert.ToBase64String(hash.ComputeHash(Encoding.UTF8.GetBytes(signature)))).Append('\n');
                        }
                    }
                    else InspectPoint(point, cache, lines);
                }
                catch (Exception) { state = "failed"; }
                answers.Write(reading ?? lines.Append("#\t").Append(state).Append('\n').ToString());
                answers.Flush();
            }
        }

        private static void InspectPoint(string[] point, CacheRequest cache, StringBuilder lines)
        {
            var place = new Point(int.Parse(point[0]), int.Parse(point[1]));
            // Los navegadores contestan la primera vez con lo que recordaban y miran después:
            // esa respuesta no vale, la buena es la segunda.
            AutomationElement.FromPoint(place);
            Thread.Sleep(AfterFirstLookMs);
            AutomationElement element;
            using (cache.Activate()) element = AutomationElement.FromPoint(place);
            for (var depth = 0; element != null && depth < 25; depth++)
            {
                Write(lines, element, Rect.Empty, Is(element, AutomationElement.IsPasswordProperty, true));
                element = TreeWalker.ControlViewWalker.GetParent(element, cache);
            }
        }

        [DllImport("user32.dll")] private static extern short GetAsyncKeyState(int key);

        // Una acción explícita, sin enfocar, sin enviar teclas y sin reintentar un resultado dudoso.
        // El identificador y la etiqueta vienen de la lectura que se aprobó, nunca del modelo.
        public static string Act(string handle, int pid, string operation, string expected)
        {
            RealPixels();
            var root = AutomationElement.FromHandle(new IntPtr(long.Parse(handle)));
            if (root.Current.ProcessId != pid) return "changed";
            var tree = root.GetUpdatedCache(Everything(TreeScope.Subtree));
            var pending = new Stack<AutomationElement>();
            pending.Push(tree);
            AutomationElement target = null;
            int count = 0;
            while (pending.Count > 0)
            {
                if (++count > 20000) return "changed";
                var node = pending.Pop();
                if (Is(node, AutomationElement.IsPasswordProperty, true)) continue;
                if (Signature(node) == expected)
                {
                    if (target != null) return "changed";
                    target = node;
                }
                foreach (var child in Inside(node)) pending.Push(child);
            }
            if (target == null) return "changed";
            var now = target.GetUpdatedCache(Everything(TreeScope.Element));
            if (Signature(now) != expected || now.Current.ProcessId != pid || now.Current.IsPassword ||
                !now.Current.IsEnabled || now.Current.IsOffscreen || root.Current.ProcessId != pid)
                return "changed";
            object pattern;
            AutomationPattern use;
            switch (operation)
            {
                case "invoke": use = InvokePattern.Pattern; break;
                case "toggle": use = TogglePattern.Pattern; break;
                case "select": use = SelectionItemPattern.Pattern; break;
                case "expand": case "collapse": use = ExpandCollapsePattern.Pattern; break;
                default: return "unsupported";
            }
            if (!now.TryGetCurrentPattern(use, out pattern)) return "unsupported";
            if (GetAsyncKeyState(27) < 0) return "cancelled";
            switch (operation)
            {
                case "invoke": ((InvokePattern)pattern).Invoke(); break;
                case "toggle": ((TogglePattern)pattern).Toggle(); break;
                case "select": ((SelectionItemPattern)pattern).Select(); break;
                case "expand": ((ExpandCollapsePattern)pattern).Expand(); break;
                case "collapse": ((ExpandCollapsePattern)pattern).Collapse(); break;
            }
            return "sent";
        }

        private static string Signature(AutomationElement node)
        {
            if (Identity(node) == "" || Is(node, AutomationElement.IsPasswordProperty, true)) return "";
            var line = new StringBuilder();
            if (!Write(line, node, Rect.Empty, false)) return "";
            var cells = line.ToString().TrimEnd('\n').Split('\t');
            return String.Join("\t", cells[8], cells[0], cells[6], cells[7], cells[5].Replace("f", ""));
        }

        private static string Identity(AutomationElement element)
        {
            var parts = Cached(element, AutomationElement.RuntimeIdProperty) as int[];
            return parts == null ? "" : string.Join(".", parts);
        }

        private static bool Write(StringBuilder lines, AutomationElement element, Rect window, bool secret)
        {
            // Solo él: hay contenedores que se dicen fuera de la vista y llevan dentro cosas que se ven.
            if (Is(element, AutomationElement.IsOffscreenProperty, true)) return false;
            var control = Cached(element, AutomationElement.ControlTypeProperty) as ControlType;
            var type = control == null ? "" : control.ProgrammaticName.Replace("ControlType.", "");
            if (!Wanted.Contains(type)) return false;
            // En los programas clásicos el "nombre" de un campo de contraseña es lo escrito en él.
            var name = secret ? "" : Clean(Cached(element, AutomationElement.NameProperty), 120);
            var limit = type == "Edit" || type == "Document" ? 600 : 200;
            var text = secret ? "" : Clean(Cached(element, ValuePattern.ValueProperty), limit);
            if (name.Length == 0 && text.Length == 0 && (type == "Text" || type == "Image")) return false;
            var place = Cached(element, AutomationElement.BoundingRectangleProperty);
            if (!(place is Rect)) return false;
            // Lo que asoma a medias se queda con su parte visible: su centro es donde se pulsa.
            var box = (Rect)place;
            if (!window.IsEmpty) box.Intersect(window);
            if (box.IsEmpty || box.Width < 1 || box.Height < 1) return false;
            lines.Append(type).Append('\t').Append((int)Math.Round(box.Left)).Append('\t').Append((int)Math.Round(box.Top))
                 .Append('\t').Append((int)Math.Round(box.Width)).Append('\t').Append((int)Math.Round(box.Height))
                 .Append('\t').Append(Marks(element, secret)).Append('\t').Append(name).Append('\t').Append(text)
                 .Append('\t').Append(Identity(element)).Append('\n');
            return true;
        }
    }
}
"@
if ($Act) {
    $expected = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine()))
    [Console]::Out.Write([MuseWin.Reader]::Act($Handles, $TargetPid, $Act, $expected))
    exit
}
if ($Page) { [Console]::Out.Write([MuseWin.Reader]::Page($Handles, $MaxNodes, $MaxMs, $WaitMs)); exit }
if ($Watch) { [MuseWin.Reader]::Wait($Handles, $MaxNodes, $MaxMs, $Base, $Parent, [Console]::Out); exit }
if ($Address) { [Console]::Out.Write([MuseWin.Reader]::PageAddress($Handles)); exit }
if ($Follow) { [MuseWin.Reader]::Follow([Console]::In, [Console]::Out, $MaxNodes, $MaxMs); exit }
[Console]::Out.Write([MuseWin.Reader]::Read($Handles, $MaxElements, $MaxNodes, $MaxMs))

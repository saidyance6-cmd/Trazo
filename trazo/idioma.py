"""Idioma de la interfaz. Los textos se escriben en español y aquí está su traducción."""
from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

IDIOMAS = {"es": "Español", "en": "English"}
actual = "es"


def tr(texto, **datos):
    """tr("Problema {n}", n=3): traduce y después rellena."""
    if actual == "en":
        texto = EN.get(texto, texto)
    return texto.format(**datos) if datos else texto


def del_sistema():
    return "es" if QLocale.system().language() == QLocale.Language.Spanish else "en"


def poner(app, cual):
    """Fija el idioma. Los botones propios de Qt (Aceptar, Cancelar…) usan su propia traducción."""
    global actual
    actual = cual if cual in IDIOMAS else "es"
    if getattr(app, "_traductor", None):
        app.removeTranslator(app._traductor)
    app._traductor = t = QTranslator(app)
    if t.load("qtbase_" + actual, QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(t)


EN = {
    # figuras y páginas
    "Línea reconocida": "Line recognized", "Flecha reconocida": "Arrow recognized", "Elipse reconocida": "Ellipse recognized",
    "Triángulo reconocido": "Triangle recognized", "Rectángulo reconocido": "Rectangle recognized", "Círculo reconocido": "Circle recognized",
    "Ya es el triple de grande": "It is already three times as large",
    "Espacio agregado a la derecha": "Space added on the right", "Espacio agregado abajo": "Space added at the bottom",
    "Esta página no tiene espacio extra": "This page has no extra space",
    "Hay apuntes en ese espacio: muévelos o bórralos primero": "There are notes in that space: move or delete them first",
    "Es la única página": "This is the only page", "Página quitada · Ctrl+Z la devuelve": "Page removed · Ctrl+Z brings it back",
    # colores
    "Negro": "Black", "Rojo": "Red", "Azul": "Blue", "Verde": "Green", "Naranja": "Orange", "Morado": "Purple", "Blanco": "White",
    "Amarillo": "Yellow", "Celeste": "Light blue", "Rosa": "Pink", "Otro color…": "Another color…", "Elige un color": "Choose a color",
    "Tamaño": "Size", "Grosor": "Thickness", "Brasa": "Ember", "Bosque": "Forest", "Claro": "Light",
    # herramientas
    "Lápiz (P)": "Pen (P)", "Resaltador (H)": "Highlighter (H)",
    "Borrador (E) · otra vez: por partes / trazo entero": "Eraser (E) · again: parts / whole stroke",
    "Texto (A) · clic en un texto para editarlo": "Text (A) · click a text to edit it",
    "Seleccionar, mover y cambiar tamaño (S)": "Select, move and resize (S)", "Desplazar (M)": "Pan (M)",
    "Línea (L) · Shift: ángulos de 15°": "Line (L) · Shift: 15° angles", "Flecha (F)": "Arrow (F)",
    "Rectángulo (R) · Shift: cuadrado": "Rectangle (R) · Shift: square", "Elipse (C) · Shift: círculo": "Ellipse (C) · Shift: circle",
    "Triángulo (T)": "Triangle (T)", "Reconocer figuras al dibujar (G)": "Recognize shapes while drawing (G)",
    "Borrador: trazo entero": "Eraser: whole stroke", "Borrador: por partes": "Eraser: parts",
    "Reconocer figuras: activado": "Shape recognition: on", "Reconocer figuras: desactivado": "Shape recognition: off",
    # barras
    "Guardar (Ctrl+S)": "Save (Ctrl+S)", "Deshacer (Ctrl+Z)": "Undo (Ctrl+Z)", "Rehacer (Ctrl+Y)": "Redo (Ctrl+Y)",
    "Exportar: PDF, imagen o copiar": "Export: PDF, image or copy", "Menú": "Menu", "Ir a una página": "Go to a page",
    "Ajustar al ancho (Ctrl+0)": "Fit width (Ctrl+0)", "Abrir PDF o .xopp (Ctrl+O)": "Open PDF or .xopp (Ctrl+O)", "Páginas": "Pages",
    "Modo noche (N): solo cambia la pantalla": "Night mode (N): only changes the screen",
    "Modo repaso (V): tapa lo resuelto para intentarlo otra vez": "Review mode (V): hides your work so you can try again",
    "Simulacro con tiempo (Ctrl+T)": "Timed mock exam (Ctrl+T)",
    "Mostrar u ocultar tu solución (Espacio)": "Show or hide your solution (Space)", "Destapar": "Show", "Tapar": "Hide",
    "Termina el repaso y deja los dos": "End the review and keep both", "Quedarme el intento": "Keep this attempt",
    "Termina el repaso y vuelve a como estaba": "End the review and go back to how it was", "Borrar intento": "Delete attempt",
    "Tiempo que queda": "Time left", "Problema en curso": "Current problem", "Problema {n}": "Problem {n}",
    "Detener o seguir el reloj": "Stop or resume the clock", "Pausa": "Pause", "Seguir": "Resume",
    "Resuelto, al siguiente (Enter)": "Solved, next one (Enter)", "Hecho": "Done", "Dejarlo para el final": "Leave it for the end",
    "Saltar": "Skip", "Acabar y ver el resultado": "Finish and see the result", "Terminar": "Finish",
    "Alejar (Ctrl+-)": "Zoom out (Ctrl+-)", "Acercar (Ctrl++)": "Zoom in (Ctrl++)", "Sin título": "Untitled",
    # menú y ajustes
    "Nuevo  (Ctrl+N)": "New  (Ctrl+N)", "Abrir…  (Ctrl+O)": "Open…  (Ctrl+O)", "Guardar  (Ctrl+S)": "Save  (Ctrl+S)",
    "Guardar como…  (Ctrl+Shift+S)": "Save as…  (Ctrl+Shift+S)", "Exportar a PDF…  (Ctrl+E)": "Export to PDF…  (Ctrl+E)",
    "Simulacro con tiempo…  (Ctrl+T)": "Timed mock exam…  (Ctrl+T)", "Mis simulacros": "My mock exams", "Ajustes": "Settings",
    "Velocidad al bajar": "Scrolling speed", "Lenta": "Slow", "Normal": "Normal", "Rápida": "Fast", "Muy rápida": "Very fast",
    "Movimiento suave": "Smooth scrolling", "Activado": "On", "Desactivado": "Off",
    "El dedo, en pantalla táctil": "Finger, on a touchscreen", "Mueve la hoja": "Moves the page", "Dibuja": "Draws",
    "Tamaño mínimo de figura": "Minimum shape size", "Pequeño": "Small", "Grande": "Large", "Memoria para páginas": "Memory for pages",
    "Colores de la app": "App colors", "Los de Serpantinum": "Same as Serpantinum", "Predeterminados": "Default",
    "Elegir un color…": "Choose a color…", "Color de los iconos": "Icon color",
    # repaso y simulacro
    "Termina primero el simulacro": "Finish the mock exam first", "Termina primero el repaso": "End the review first",
    "Tu solución está tapada. ¡Inténtalo de nuevo!": "Your solution is hidden. Try again!",
    "Nada de mirar: el simulacro sigue": "No peeking: the mock exam is still running",
    "¿Qué hago con tu nuevo intento?": "What should I do with your new attempt?", "Borrarlo": "Delete it", "Conservarlo": "Keep it",
    "Seguir repasando": "Keep reviewing",
    "El simulacro está en marcha: usa Terminar para acabarlo": "The mock exam is running: use Finish to end it",
    "Simulacro con tiempo": "Timed mock exam", "Sin corregir figuras, como en papel": "No shape correction, like on paper",
    "Empezar en la página": "Start on page", "Minutos": "Minutes", "Del problema": "From problem", "Al problema": "To problem",
    "Se tapa lo que ya resolviste y no se puede destapar hasta el final.": "What you already solved is hidden and cannot be shown until the end.",
    "Empezar": "Start", "Cancelar": "Cancel", "¡Empieza! Enter cuando termines cada problema": "Go! Press Enter when you finish each problem",
    "Quedan 5 minutos": "5 minutes left", "Queda 1 minuto": "1 minute left", "Está en pausa": "It is paused",
    "¡Se acabó el tiempo!": "Time is up!", "Simulacro terminado": "Mock exam finished",
    "No pude guardar el resultado: {e}": "I could not save the result: {e}", "Resultado del simulacro": "Mock exam result",
    "{h} de {t} hechos en {u}   ·   {b} bien, {m} mal, {d} con duda": "{h} of {t} done in {u}   ·   {b} right, {m} wrong, {d} unsure",
    "Ir a su página": "Go to its page", "No llegaste a este": "You did not get to this one", "  el más lento": "  the slowest",
    "saltado": "skipped", "sin resolver": "not solved", "Bien": "Right", "Mal": "Wrong", "Duda": "Unsure", "mal": "wrong", "duda": "unsure",
    "Ver / tapar mi solución": "Show / hide my solution", "Listo": "Done",
    "Todavía no hay simulacros: empieza uno con Ctrl+T": "No mock exams yet: start one with Ctrl+T",
    "{f}  ·  {a}  ·  {b} bien de {t}  ·  {u} de {m} min": "{f}  ·  {a}  ·  {b} right of {t}  ·  {u} of {m} min",
    "  ·  interrumpido": "  ·  interrupted", "Simulacros (doble clic: ver o calificar)": "Mock exams (double-click: view or grade)",
    "Simulacro del {f}": "Mock exam, {f}", "{a}  ·  problema {n}  ·  {m}": "{a}  ·  problem {n}  ·  {m}", "  ·  pág. {g}": "  ·  p. {g}",
    "No encuentro ese archivo": "I cannot find that file",
    "Para repetir (doble clic: ir a la página)": "To repeat (double-click: go to the page)",
    "otra ventana está usando el historial": "another window is using the history",
    "Simulacro recuperado y en pausa: pulsa Seguir": "Mock exam recovered and paused: press Resume",
    # pegar y páginas
    "Imagen pegada: muévela, o arrastra el punto de la esquina para cambiar el tamaño": "Image pasted: move it, or drag the corner dot to resize it",
    "No hay ninguna imagen ni texto copiado": "There is no image or text copied",
    "Agregar cuadriculada": "Add squared page", "Agregar rayada": "Add lined page", "Agregar punteada": "Add dotted page",
    "Agregar en blanco": "Add blank page", "Más espacio a la derecha": "More space on the right", "Más espacio abajo": "More space at the bottom",
    "Quitar espacio extra": "Remove extra space", "Quitar esta página": "Remove this page", "Ir a": "Go to", "Página:": "Page:",
    # archivos
    "No pude autoguardar: {e}": "Autosave failed: {e}",
    "Hay un simulacro en marcha.\n¿Lo termino ahora?": "A mock exam is running.\nEnd it now?",
    "Hay cambios sin guardar.": "There are unsaved changes.", "Guardar": "Save", "Salir sin guardar": "Leave without saving", "Abrir": "Open",
    "Apuntes y PDF (*.xopp *.pdf);;Todo (*)": "Notes and PDF (*.xopp *.pdf);;All (*)", "Apuntes (*.xopp)": "Notes (*.xopp)",
    "No pude abrir el archivo.\n\n{e}": "I could not open the file.\n\n{e}",
    "Ya tienes apuntes de este archivo:\n{a}\n\n¿Los abro?": "You already have notes for this file:\n{a}\n\nOpen them?",
    "Abrir mis apuntes": "Open my notes", "Empezar de cero": "Start from scratch", "%d/%m/%Y a las %H:%M": "%Y-%m-%d at %H:%M",
    "Trazo se cerró sin guardar.\nHay una copia del {f}.\n\n¿Recupero esos cambios?": "Trazo closed without saving.\nThere is a copy from {f}.\n\nRecover those changes?",
    "Recuperar": "Recover", "Borrar la copia": "Delete the copy", "Ahora no": "Not now",
    "La copia de recuperación no se pudo leer: {e}": "The recovery copy could not be read: {e}",
    "No encuentro el PDF de fondo:\n{a}\n\nTus apuntes están a salvo. Si lo moviste, dime dónde está.":
        "I cannot find the background PDF:\n{a}\n\nYour notes are safe. If you moved it, tell me where it is.",
    "Buscar PDF…": "Find PDF…", "Seguir sin el fondo": "Continue without it", "Buscar el PDF": "Find the PDF",
    "Ese PDF no se puede leer o tiene menos páginas que tus apuntes.": "That PDF cannot be read or has fewer pages than your notes.",
    "Apuntes": "Notes", "Apuntes.xopp": "Notes.xopp", "Guardar como": "Save as", "Ya existe {a}. ¿Lo reemplazo?": "{a} already exists. Replace it?",
    "No se guardó.\n\n{e}": "It was not saved.\n\n{e}", "Guardado: ": "Saved: ", " (sin el intento del repaso)": " (without the review attempt)",
    "Exportar a PDF": "Export to PDF", " (anotado).pdf": " (annotated).pdf", "No se exportó.\n\n{e}": "It was not exported.\n\n{e}",
    "Exportado: ": "Exported: ", "Todo a PDF…  (Ctrl+E)": "Everything to PDF…  (Ctrl+E)",
    "Copiar página como imagen  (Ctrl+C)": "Copy page as image  (Ctrl+C)", "Copiar un recorte  (Ctrl+Shift+C)": "Copy a crop  (Ctrl+Shift+C)",
    "Guardar página como PNG…": "Save page as PNG…", "Guardar un recorte como PNG…": "Save a crop as PNG…",
    "No pude crear la imagen.\n\n{e}": "I could not create the image.\n\n{e}",
    "Recorte copiado · pégalo con Ctrl+V": "Crop copied · paste it with Ctrl+V",
    "Página {n} copiada · pégala con Ctrl+V": "Page {n} copied · paste it with Ctrl+V",
    "{a} - pág {n}.png": "{a} - page {n}.png", "{a} - pág {n} (recorte).png": "{a} - page {n} (crop).png",
    "Guardar imagen": "Save image", "Imagen PNG (*.png)": "PNG image (*.png)", "Imagen guardada: ": "Image saved: ",
    "No se pudo guardar la imagen en esa carpeta.": "The image could not be saved in that folder.",
    "Arrastra sobre la parte que quieres · Esc cancela": "Drag over the part you want · Esc cancels",
    "Muy pequeño: arrastra un poco más": "Too small: drag a bit more", "No pude leer esa imagen": "I could not read that image",
    # errores del documento
    "Falta pikepdf o qpdf para exportar.": "pikepdf or qpdf is needed to export.",
    "No pude leer el PDF (¿dañado o con contraseña?)": "I could not read the PDF (damaged or password-protected?)",
    "No es un archivo de Xournal++": "This is not a Xournal++ file",
    "El archivo tenía caracteres dañados y lo reparé. Guárdalo para dejarlo bien.": "The file had damaged characters and I repaired it. Save it to keep the fix.",
    "Un elemento de la página {n} no se pudo leer: {e}": "An item on page {n} could not be read: {e}",
    "El archivo no se podría volver a abrir ({e}). El anterior sigue intacto.": "The file could not be opened again ({e}). The previous one is intact.",
    "No pude leer el PDF de fondo: {a}": "I could not read the background PDF: {a}",
    "Ese es el PDF original; elige otro nombre.": "That is the original PDF; choose another name.",
    "No encuentro el PDF de fondo: {a}": "I cannot find the background PDF: {a}",
}

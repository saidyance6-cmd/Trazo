# Trazo

Apuntes a mano sobre PDF para **Linux, Windows y macOS**, con reconocimiento de figuras y simulacros con tiempo.

*Handwritten notes on PDFs with shape recognition and timed practice exams. The interface is available in Spanish and English: it asks the first time you open it.*

[![Descargar para Windows](https://img.shields.io/badge/Descargar-Windows-0078D4?style=for-the-badge)](https://github.com/saidyance6-cmd/Trazo/releases/latest/download/Trazo-Windows.zip)
[![Descargar para macOS](https://img.shields.io/badge/Descargar-Mac-444444?style=for-the-badge)](https://github.com/saidyance6-cmd/Trazo/releases/latest/download/Trazo-macOS.zip)
[![Descargar para Linux](https://img.shields.io/badge/Descargar-Linux-E95420?style=for-the-badge)](https://github.com/saidyance6-cmd/Trazo/releases/latest/download/Trazo-Linux.tar.gz)

Descomprime el archivo y abre **Trazo**. No hace falta instalar nada más. En Mac necesitas chip Apple (M1 o más nuevo).

![Trazo con una hoja de ejercicios](recursos/captura.png)

## Qué hace

- **Figuras:** dibujas a mano una línea, flecha, triángulo, rectángulo, círculo o elipse y queda bien hecha. `Ctrl+Z` devuelve tu dibujo.
- **El lápiz escribe y el dedo mueve la hoja**, para que la palma no raye. Si no tienes lápiz, cámbialo en *Ajustes*.
- **Lápiz con presión**, resaltador, borrador por partes o entero, texto e imágenes pegadas.
- **Simulacro con tiempo:** tapa lo que ya resolviste, mide cuánto tardas en cada problema y guarda cuáles debes repetir.
- **Modo repaso:** esconde tu solución para intentarlo de nuevo y comparar.
- **Espacio extra** a la derecha o abajo cuando no te alcanza la hoja.
- **Modo noche** y paletas de colores que no alteran el PDF.
- **Exporta** a PDF o PNG, y copia una página o un recorte para pegarlo en un chat.
- **Memoria con tope:** el PDF se dibuja en un proceso aparte y solo se guarda lo que ves.

![Modo noche durante un simulacro](recursos/captura-noche.png)

## Instalar

**Linux**, desde el código y sin sudo:

```bash
./instalar.sh            # lo agrega al menú de aplicaciones
./instalar.sh --quitar   # lo desinstala; no borra tus apuntes
```

**Windows y macOS:** usa los botones de arriba, descomprime el archivo y abre Trazo. Como no está firmado, el sistema avisará que el desarrollador es desconocido.

**Con Python 3.10 o más nuevo**, en cualquiera de los tres:

```bash
python -m pip install .
trazo
```

> **Estado:** probado en Linux (Arch, Wayland). En Windows y macOS es **experimental**: si algo falla, abre un *issue*.

## Atajos

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| `P` | Lápiz | `Ctrl+S` | Guardar |
| `H` | Resaltador | `Ctrl+E` | Exportar a PDF |
| `E` | Borrador (otra vez: por partes o entero) | `Ctrl+C` | Copiar la página como imagen |
| `A` | Texto | `Ctrl+Shift+C` | Copiar un recorte |
| `S` | Seleccionar | `Ctrl+V` | Pegar imagen o texto |
| `M` | Desplazar | `Ctrl+T` | Simulacro con tiempo |
| `L` `F` `R` `C` `T` | Línea, flecha, rectángulo, elipse, triángulo | `V` / `Espacio` | Repaso / destapar |
| `G` | Reconocer figuras | `N` | Modo noche |

En macOS, `Ctrl` es `⌘`.

## Tus archivos

Trazo guarda en `.xopp`, el formato de [Xournal++](https://xournalpp.github.io/), y nunca escribe sobre el PDF ni sobre un `.xopp` creado por otro programa: guarda aparte, como `nombre (Trazo).xopp`. El `.xopp` no contiene el PDF, solo su ubicación: no lo borres. Si lo mueves, Trazo lo busca junto a tus apuntes o te pregunta dónde está.

Mientras escribes hace una copia de recuperación cada 20 segundos (cada 10 durante un simulacro). Si se apaga la PC, al volver a abrir el archivo te ofrece recuperarla, con el reloj del simulacro incluido.

Las páginas con espacio extra se ven descuadradas en Xournal++.

Trazo es un proyecto independiente, no afiliado a Xournal++. No se conecta a internet.

## Desarrollo

```bash
python iniciar.py            # abrir sin instalar
python pruebas/probar.py     # pruebas
python empaquetar.py         # programa listo para tu sistema
```

| Archivo | Contenido |
|---|---|
| `trazo/ventana.py` | Ventana, lienzo y herramientas |
| `trazo/documento.py` | Lectura y escritura de `.xopp`, exportación |
| `trazo/motor.py` | Proceso que dibuja el PDF |
| `trazo/formas.py` | Reconocimiento de figuras |
| `trazo/idioma.py` | Textos en inglés |
| `trazo/simulacro.py` | Reloj e historial |
| `trazo/noche.py`, `trazo/plataforma.py` | Modo noche; diferencias entre sistemas |

Si usas el escritorio Serpantinum, Trazo toma sus colores en vivo.

Hecho con ayuda de IA (Claude). Creado por yanxi. Licencia [MIT](LICENSE).

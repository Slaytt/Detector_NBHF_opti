"""Fill nbhfapp/i18n/nbhfapp_es.ts with the Spanish texts below, then compile the .qm.

After adding or changing a text of the interface, from the root of the repository:
    .venv/bin/pyside6-lupdate nbhfapp/*.py -ts nbhfapp/i18n/nbhfapp_es.ts -no-obsolete
    .venv/bin/python tools/translate_es.py
"""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TS = ROOT / "nbhfapp" / "i18n" / "nbhfapp_es.ts"

ES = {
    # table of candidates
    "Time (s)": "Tiempo (s)",
    "Ch.": "Canal",
    "Amplitude": "Amplitud",
    "× threshold": "× umbral",
    "Click level": "Nivel del clic",
    "Ref. level": "Nivel de ref.",
    "Ratio": "Cociente",
    "Peak (kHz)": "Pico (kHz)",
    "Decision": "Decisión",
    "Accepted": "Aceptado",
    "Rejected": "Rechazado",
    # export
    "Export": "Exportar",
    "Export…": "Exportar…",
    "{n} file(s), with level ratio threshold {seuil} and channel merge {fusion} ms.":
        "{n} archivo(s), con umbral del cociente de niveles {seuil} y fusión de canales {fusion} ms.",
    "Raven selection tables": "Tablas de selección de Raven",
    "One click per line": "Un clic por línea",
    "Clicks grouped in trains, largest gap": "Clics agrupados en trenes, intervalo máximo",
    "Detection dates (Res_*.txt) and summary (BilanTot.txt)":
        "Fechas de detección (Res_*.txt) y resumen (BilanTot.txt)",
    "Choose…": "Elegir…",
    "Folder:": "Carpeta:",
    # header of the exported BilanTot.txt ("File" is below)
    "Level ratio threshold: {seuil}, amplitude threshold (× std) {coef}, "
    "filter low cut-off {low} Hz, filter high cut-off {high} Hz,":
        "Umbral del cociente de niveles: {seuil}, umbral de amplitud (× desv. estándar) {coef}, "
        "filtro, corte bajo {low} Hz, filtro, corte alto {high} Hz,",
    "Click band {f1clic} - {f2clic} Hz, reference band {f1} - {f2} Hz":
        "Banda del clic {f1clic} - {f2clic} Hz, banda de referencia {f1} - {f2} Hz",
    "Detections:": "Detecciones:",
    "channel 1": "canal 1",
    "channel 2": "canal 2",
    "total": "total",
    # files
    "Add files…": "Añadir archivos…",
    "Add folder…": "Añadir carpeta…",
    "Add files": "Añadir archivos",
    "Add folder": "Añadir carpeta",
    "Remove": "Quitar",
    "Run": "Calcular",
    "Stop": "Detener",
    "Stops after the file being processed": "Se detiene al terminar el archivo en curso",
    "File": "Archivo",
    "Duration": "Duración",
    "Status": "Estado",
    "Detections": "Detecciones",
    "Results folder": "Carpeta de resultados",
    "Results folder:": "Carpeta de resultados:",
    "Waiting": "En espera",
    "Running…": "Calculando…",
    "Done": "Terminado",
    "Error": "Error",
    "No file": "Ningún archivo",
    "{done} of {total} done, {errors} in error": "{done} de {total} terminados, {errors} con error",
    "{done} of {total} done": "{done} de {total} terminados",
    "WAV files (*.wav *.WAV)": "Archivos WAV (*.wav *.WAV)",
    # summary
    "Candidates": "Candidatos",
    "Total": "Total",
    "Peaks of the filtered signal above the amplitude threshold (× std of the chunk)":
        "Picos de la señal filtrada por encima del umbral de amplitud (× desv. estándar del trozo)",
    "Candidates whose click level is above the level ratio threshold × reference level":
        "Candidatos cuyo nivel del clic supera el umbral del cociente × el nivel de referencia",
    "Accepted candidates left after merging the two channels":
        "Candidatos aceptados que quedan tras fusionar los dos canales",
    # main window
    "NBHF click detector": "Detector de clics NBHF",
    "Quit": "Salir",
    "Main": "Principal",
    "The low cut-off of the filter must be under the high cut-off.":
        "La frecuencia de corte baja del filtro debe ser menor que la alta.",
    "The click band must go from a lower to a higher frequency.":
        "La banda del clic debe ir de una frecuencia menor a una mayor.",
    "The reference band must go from a lower to a higher frequency.":
        "La banda de referencia debe ir de una frecuencia menor a una mayor.",
    "Choose a results folder first.": "Elija primero una carpeta de resultados.",
    "The results folder cannot be created:": "No se puede crear la carpeta de resultados:",
    "Stopping after the current file…": "Deteniendo al terminar el archivo en curso…",
    "{n} file(s) processed in {seconds} s": "{n} archivo(s) procesado(s) en {seconds} s",
    "The computation stopped unexpectedly (code {code}).": "El cálculo se detuvo de forma inesperada (código {code}).",
    "The export failed:": "La exportación falló:",
    "{n} file(s) written in {folder}": "{n} archivo(s) escrito(s) en {folder}",
    # parameters
    "Filter, low cut-off": "Filtro, corte bajo",
    "Filter, high cut-off": "Filtro, corte alto",
    "Amplitude threshold (× std)": "Umbral de amplitud (× desv. estándar)",
    "Silenced around a peak": "Silenciado alrededor de un pico",
    "Click band, from": "Banda del clic, desde",
    "Click band, to": "Banda del clic, hasta",
    "Reference band, from": "Banda de referencia, desde",
    "Reference band, to": "Banda de referencia, hasta",
    "Chunk duration": "Duración del trozo",
    "Level ratio threshold": "Umbral del cociente de niveles",
    "Merge of the two channels": "Fusión de los dos canales",
    "Preset:": "Preajuste:",
    "modified": "modificado",
    # results
    "Parameters changed since this run: these results were computed with the previous ones. Run again to update them.":
        "Los parámetros cambiaron desde este cálculo: estos resultados se obtuvieron con los anteriores. "
        "Vuelva a calcular para actualizarlos.",
    "All candidates": "Todos los candidatos",
    "Accepted only": "Solo aceptados",
    "Rejected only": "Solo rechazados",
    "No result for this file yet": "Aún no hay resultados para este archivo",
    "{candidates} candidates, {accepted} accepted, {merged} after merging the channels":
        "{candidates} candidatos, {accepted} aceptados, {merged} tras fusionar los canales",
    "Candidates of {name}": "Candidatos de {name}",
    "False positives": "Falsos positivos",
    "Export false positives…": "Exportar falsos positivos…",
    "Export false positives": "Exportar falsos positivos",
    "Raven selection table of the false positives of this file, to check them in Raven":
        "Tabla de selección de Raven con los falsos positivos de este archivo, para revisarlos en Raven",
    "Raven selection tables (*.txt)": "Tablas de selección de Raven (*.txt)",
    "{n} false positive(s) written in {path}": "{n} falso(s) positivo(s) escrito(s) en {path}",
    "{n} false positive(s), tolerance {tolerance} ms": "{n} falso(s) positivo(s), tolerancia {tolerance} ms",
    "Add the annotations of this file in the Calibration tab":
        "Añada las anotaciones de este archivo en la pestaña Calibración",
    # calibration
    "Calibration": "Calibración",
    "Compute metrics": "Calcular métricas",
    "Runs the detector on the annotated files with the parameters of the panel, and computes the grid of the two thresholds":
        "Ejecuta el detector en los archivos anotados con los parámetros del panel y calcula la cuadrícula "
        "de los dos umbrales",
    "Annotated files": "Archivos anotados",
    "Grid": "Cuadrícula",
    "Curve": "Curva",
    "Batches": "Lotes",
    "Add annotations…": "Añadir anotaciones…",
    "Raven selection tables, or text files with one time (s) per line. The audio file of the same folder is found by its name.":
        "Tablas de selección de Raven, o archivos de texto con un tiempo (s) por línea. El archivo de audio "
        "de la misma carpeta se encuentra por su nombre.",
    "Choose audio file…": "Elegir archivo de audio…",
    "Annotations": "Anotaciones",
    "Audio file": "Archivo de audio",
    "Clicks": "Clics",
    "A detection and an annotation closer than this make a pair":
        "Una detección y una anotación más cercanas que esto forman un par",
    "Tolerance": "Tolerancia",
    "From": "Desde",
    "To": "Hasta",
    "Step": "Paso",
    "Rows: level ratio threshold. Columns: amplitude threshold (× std). ★ best F1, • parameters of the panel when the batch was computed.":
        "Filas: umbral del cociente de niveles. Columnas: umbral de amplitud (× desv. estándar). "
        "★ mejor F1, • parámetros del panel cuando se calculó el lote.",
    "Use these parameters": "Usar estos parámetros",
    "Puts the parameters of this batch, with these two thresholds, in the parameters panel":
        "Pone los parámetros de este lote, con estos dos umbrales, en el panel de parámetros",
    "One curve per level ratio threshold": "Una curva por umbral del cociente de niveles",
    "One curve per amplitude threshold": "Una curva por umbral de amplitud",
    "Best points of the checked batches": "Mejores puntos de los lotes marcados",
    "Export image…": "Exportar imagen…",
    "Recall": "Sensibilidad",
    "Precision": "Precisión",
    "Batch": "Lote",
    "Files": "Archivos",
    "Changed parameters": "Parámetros modificados",
    "Best F1": "Mejor F1",
    "At": "En",
    "Checked batches are drawn by the curve “Best points of the checked batches”":
        "Los lotes marcados se dibujan en la curva «Mejores puntos de los lotes marcados»",
    "Parameters that differ from the preset, the two thresholds aside":
        "Parámetros que difieren del preajuste, aparte de los dos umbrales",
    "Remove batch": "Quitar lote",
    "Export CSV…": "Exportar CSV…",
    "Every cell of every batch, with its parameters": "Cada celda de cada lote, con sus parámetros",
    "Not found in the folder of the annotations: choose it":
        "No se encontró en la carpeta de las anotaciones: elíjalo",
    "Unreadable": "Ilegible",
    "No audio file": "Sin archivo de audio",
    "Ready": "Listo",
    "Add annotations": "Añadir anotaciones",
    "Annotations (*.txt);;All files (*)": "Anotaciones (*.txt);;Todos los archivos (*)",
    "Audio file of {name}": "Archivo de audio de {name}",
    "Add annotation files, each with its audio file, first.":
        "Añada primero archivos de anotaciones, cada uno con su archivo de audio.",
    "Each grid must go from a value to a larger or equal one.":
        "Cada cuadrícula debe ir de un valor a otro mayor o igual.",
    "The grid has more than {n} cells: take a larger step.":
        "La cuadrícula tiene más de {n} celdas: elija un paso mayor.",
    "Running the detector on {n} file(s) at {coef} × std…":
        "Ejecutando el detector en {n} archivo(s) a {coef} × desv. estándar…",
    "Computed": "Calculado",
    "Stopped: no batch made. The files already run are kept.":
        "Detenido: no se creó ningún lote. Se conservan los archivos ya calculados.",
    "No file could be processed: no batch made.":
        "No se pudo procesar ningún archivo: no se creó ningún lote.",
    "Batch {n}: {files} file(s), {annotations} annotations.":
        "Lote {n}: {files} archivo(s), {annotations} anotaciones.",
    "Best F1 {f1} at {coef} × std, ratio {seuil}.":
        "Mejor F1 {f1} con {coef} × desv. estándar, cociente {seuil}.",
    "{n} file(s) left out (error).": "{n} archivo(s) excluido(s) (error).",
    "Amplitude threshold {coef} × std, level ratio threshold {seuil}":
        "Umbral de amplitud {coef} × desv. estándar, umbral del cociente de niveles {seuil}",
    "TP {tp}, FP {fp}, FN {fn}": "VP {tp}, FP {fp}, FN {fn}",
    "Precision {p}, recall {r}, F1 {f1}": "Precisión {p}, sensibilidad {r}, F1 {f1}",
    "Batch {n}": "Lote {n}",
    "ratio {seuil}": "cociente {seuil}",
    "{coef} × std": "{coef} × desv. est.",
    "Export image": "Exportar imagen",
    "PNG image (*.png);;SVG image (*.svg)": "Imagen PNG (*.png);;Imagen SVG (*.svg)",
    "Image written: {path}": "Imagen escrita: {path}",
    "{coef} × std, ratio {seuil}": "{coef} × desv. est., cociente {seuil}",
    "Export CSV": "Exportar CSV",
    "CSV files (*.csv)": "Archivos CSV (*.csv)",
    "CSV written: {path}": "CSV escrito: {path}",
    "A run is going on: the parameters cannot change now.":
        "Hay un cálculo en curso: los parámetros no pueden cambiar ahora.",
    "Parameters of the grid copied: run the detector to apply them to the files.":
        "Parámetros de la cuadrícula copiados: ejecute el detector para aplicarlos a los archivos.",
}


def main():
    tree = ET.parse(TS)
    missing = []
    for message in tree.getroot().iter("message"):
        source = message.find("source").text
        translation = message.find("translation")
        if source in ES:
            translation.text = ES[source]
            translation.attrib.pop("type", None)
        else:
            missing.append(source)
    tree.write(TS, encoding="utf-8", xml_declaration=True)
    for source in missing:
        print("no Spanish text for:", repr(source))

    lrelease = Path(sys.executable).parent / "pyside6-lrelease"
    subprocess.run([str(lrelease), str(TS), "-qm", str(TS.with_suffix(".qm"))], check=True)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

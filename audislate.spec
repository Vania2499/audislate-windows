# PyInstaller, modalità cartella (Fase 8a). Si costruisce con:  .venv\Scripts\python.exe -m PyInstaller audislate.spec --noconfirm
# Risultato: dist\Audislate\Audislate.exe (+ _internal). UPX spento di proposito (provoca falsi allarmi dell'antivirus).
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules, copy_metadata

# Pacchetti nostri: alcuni moduli si importano in modo indiretto (lavoratore, estrattori), li includo tutti.
nascosti = []
for pacchetto in ("extractors", "textprep", "engines", "audio", "project", "ui", "messaggi"):
    nascosti += collect_submodules(pacchetto)
nascosti += ["extractor", "gui", "percorsi"]
# keyring (Fase 9b) trova i backend con importlib.metadata: servono i moduli e i metadati (entry point).
nascosti += collect_submodules("keyring") + collect_submodules("win32ctypes")
dati_extra = copy_metadata("keyring")

binari = collect_dynamic_libs("sherpa_onnx")

esclusi = [
    "pytest", "tkinter", "matplotlib", "scipy", "pandas", "IPython", "unittest",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuickWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtSvg",
    "PySide6.QtOpenGL", "PySide6.QtDesigner", "PySide6.QtTest",
]

a = Analysis(["main.py"], pathex=["."], binaries=binari, datas=[("ui/risorse/logo.png", "ui/risorse"), ("ui/risorse/copertina_predefinita.jpg", "ui/risorse"), ("textprep/lingue/dati", "textprep/lingue/dati"),("LICENZE_TERZE_PARTI.txt", "."),
                                           ("licenses/LGPL-3.0.txt", "licenses"), ("licenses/GPL-3.0.txt", "licenses"),
                                           ("licenses/Apache-2.0-sherpa-onnx.txt", "licenses"), ("licenses/MIT-onnxruntime.txt", "licenses"), ("licenses/terze-parti", "licenses/terze-parti"), ("LICENSE", ".")] + dati_extra,
             hiddenimports=nascosti, excludes=esclusi, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Audislate", console=False, upx=False,
          icon="ui/risorse/audislate.ico")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Audislate")

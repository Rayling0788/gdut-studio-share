from PyInstaller.utils.hooks import copy_metadata
from pathlib import Path
assets=[('electives.example.json','.'),('LICENSE','.'),('NOTICE.md','.')]
for dist in ('mcp','gduter-py','PySide6_Essentials','shiboken6','pywin32'):
    assets+=copy_metadata(dist)
def analyze(file):
    return Analysis([file],pathex=['vendor'],datas=assets,
        hiddenimports=['gdut_course_grabber.core.grabber','gduter.client','win32crypt','win32timezone','network_check','run_clock'],
        excludes=['tkinter','unittest.test','PySide6.QtQml','PySide6.QtQuick','PySide6.QtWebEngineWidgets','PySide6.QtOpenGL','PySide6.QtOpenGLWidgets','PySide6.QtPdf','PySide6.QtPrintSupport','PySide6.QtDesigner','PySide6.QtTest','PySide6.QtNetwork','PySide6.QtMultimedia','PySide6.QtDBus','PySide6.QtSql','PySide6.QtXml','PySide6.QtHelp'])
gui=analyze('studio.py')
bridge=analyze('studio_core.py')
def executable(a,name,console):
    return EXE(PYZ(a.pure),a.scripts,[],exclude_binaries=True,name=name,icon='studio.ico',console=console,upx=False)
window=executable(gui,'GDUT Studio',False)
worker=executable(bridge,'GDUT-Bridge',True)
bundle=COLLECT(window,worker,gui.binaries,bridge.binaries,gui.datas,bridge.datas,upx=False,name='GDUT Studio Share')

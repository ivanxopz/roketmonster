# Paquete Windows

ROKETMONSTER 0.3.3 se distribuye como una carpeta portable de Windows x64. El
usuario no necesita instalar Python, pero debe conservar juntos el ejecutable y
la carpeta `_internal`.

## Construcción reproducible

Desde PowerShell, con el entorno virtual preparado:

```powershell
.venv\Scripts\pip install -e ".[dev]"
.\scripts\build_windows.ps1
.\scripts\smoke_windows_package.ps1
```

El primer script genera `dist\ROKETMONSTER\ROKETMONSTER-0.3.3.exe` y el archivo
`output\ROKETMONSTER-0.3.3-windows-x64.zip`, cuyo binario visible se llama
`ROKETMONSTER-0.3.3.exe`. El segundo inicia el ejecutable sin
interacción, aplica las migraciones sobre una base nueva y comprueba la interfaz.
La construcción también genera un archivo `.sha256` para verificar la integridad.

## Uso

1. Descomprima el ZIP completo en una carpeta local.
2. Ejecute `ROKETMONSTER-0.3.3.exe`; no mueva solamente el `.exe`.
3. Los datos quedan en `%LOCALAPPDATA%\ROKETMONSTER\data`.
4. Las credenciales permanecen en el almacén seguro de Windows.

Puede definir `ROKETMONSTER_DATA_DIR` antes de iniciar para utilizar otra carpeta
persistente. Respáldela antes de actualizar o cambiar de equipo.

## Seguridad de distribución

Esta versión no está firmada digitalmente y Windows SmartScreen puede mostrar una
advertencia. El ZIP no debe publicarse hasta incorporar firma de código, hash de
release y prueba en un segundo equipo. Los artefactos `build`, `dist` y `output`
se excluyen de Git; el repositorio conserva solo la receta reproducible.

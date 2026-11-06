# Servidor de impresora USB a TCP RAW 9100 para Windows (v2)

Esta version corrige el problema identificado en la instalacion anterior: `server.py` exige `--printer`, y NSSM tiene que pasarle el nombre de la impresora.

## Requisitos
- Windows 10/11, impresora USB instalada y que imprima localmente.
- Python 3 y `pywin32`: `py -m pip install pywin32`.
- NSSM: https://nssm.cc/download. Este ZIP NO incluye NSSM; copia el ejecutable **win64/nssm.exe** a la misma carpeta de estos archivos, por ejemplo `C:\impre\nssm.exe`.
- Ejecutar PowerShell **como administrador** para registrar o modificar el servicio y el firewall.

## A. Instalar en el PC que tiene la impresora USB
1. Extraer TODO en `C:\impre`.
2. `Get-Printer | Select-Object Name,PortName` para revisar el nombre de la impresora.
3. Instalar Python y pywin32 si hace falta: `py -m pip install pywin32`.
4. Prueba manual opcional: `powershell -ExecutionPolicy Bypass -File C:\impre\manual_test.ps1`. Escribe el nombre EXACTO y verifica que el puerto abra. Detenlo con Ctrl+C antes de activar NSSM.
5. Instalar o actualizar NSSM: `powershell -ExecutionPolicy Bypass -File C:\impre\install_service.ps1`. Escribe el nombre EXACTO. Este script instala o actualiza `PrintServer9100`, con parametros, autoarranque, dependencia de Spooler y logs.
6. Firewall LAN privado: `powershell -ExecutionPolicy Bypass -File C:\impre\firewall.ps1`.
7. Iniciar: `Start-Service PrintServer9100`.
8. Comprobar: `Get-Service PrintServer9100` y `Get-NetTCPConnection -LocalPort 9100 -State Listen`.
9. Si falla: `Get-Content C:\impre\stderr.log -Tail 30` y `powershell -ExecutionPolicy Bypass -File C:\impre\test_server.ps1`.

**Importante:** Si habia una tarea programada creada por `register_startup.ps1` en el paquete previo, deshabilitarla para evitar que dos procesos compitan por el puerto: `Disable-ScheduledTask -TaskName USB-TCP9100-PrintServer` (si existe). Detener tambien cualquier `py server.py ...` ejecutado manualmente antes de iniciar el servicio.

## B. Registrar en otro PC Windows
1. Identifica la IP del servidor USB con `ipconfig`. Recomendado: reserva DHCP (ejemplo `192.168.1.100`).
2. En el PC cliente: `Test-NetConnection 192.168.1.100 -Port 9100` (sustituye por IP real). Debe dar `TcpTestSucceeded : True`.
3. Configuracion > Bluetooth y dispositivos > Impresoras y escaneres > Agregar > Agregar manualmente.
4. Selecciona **Agregar una impresora por direccion TCP/IP o nombre de host**.
5. Tipo `Dispositivo TCP/IP`, IP de la PC servidor y DESACTIVAR deteccion automatica.
6. En la pantalla **Se requiere informacion adicional acerca de puertos**, selecciona **Personalizado** > **Configuracion...** > protocolo **RAW**, puerto **9100**, desmarcar **Estado SNMP habilitado**. Luego Siguiente.
7. Selecciona el controlador correcto del fabricante, configurado para emitir datos RAW compatibles con la impresora, y finaliza.
8. Realiza una prueba de impresion. Una pagina de prueba de Windows solo funcionara si el controlador genera datos compatibles con el hardware.

## C. Prueba directa ESC/POS
Si la impresora usa ESC/POS, desde un equipo con Python: `py test_client.py 192.168.1.100`.
Esto envia bytes ESC/POS directamente; no convierte PDF ni archivos Word.

## Limitaciones y seguridad
- Solo redes locales confiables, sin exponer el puerto 9100 a Internet. El protocolo RAW 9100 no autentica ni cifra.
- El puente espera hasta que el cliente cierre el sentido de escritura de la conexion TCP. Algunos drivers mantienen conexiones abiertas y no son compatibles con este esquema simple.
- El servicio debe ejecutarse bajo una cuenta que tenga permisos para imprimir en la cola USB. Si LocalSystem no la ve, configurar Log on de NSSM con una cuenta de servicio autorizada.
- El puente no traduce PCL, PostScript, PDF, Word o GDI a ESC/POS; el driver/cliente debe generar datos compatibles con la impresora.
- El limite por trabajo es de 20 MiB y timeout de 30 segundos.

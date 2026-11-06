# Servidor de impresora USB a TCP RAW 9100 para Windows (v3)

El servidor expone una cola de impresion USB de Windows como TCP RAW 9100. NSSM pasa a `server.py` el nombre exacto de la impresora y la lista opcional de clientes autorizados.

## Requisitos
- Windows 10/11, impresora USB instalada y que imprima localmente.
- Python 3 y dependencias: `py -m pip install -r C:\impre\requirements.txt`.
- NSSM: https://nssm.cc/download. Este ZIP NO incluye NSSM; copia el ejecutable **win64/nssm.exe** a la misma carpeta de estos archivos, por ejemplo `C:\impre\nssm.exe`.
- Ejecutar PowerShell **como administrador** para registrar o modificar el servicio y el firewall.

## A. Instalar en el PC que tiene la impresora USB
1. Extraer TODO en `C:\impre`.
2. `Get-Printer | Select-Object Name,PortName` para revisar el nombre de la impresora.
3. Instalar Python y las dependencias: `py -m pip install -r C:\impre\requirements.txt`.
4. Prueba manual opcional: `powershell -ExecutionPolicy Bypass -File C:\impre\manual_test.ps1`. Escribe el nombre EXACTO y verifica que el puerto abra. Detenlo con Ctrl+C antes de activar NSSM.
5. Instalar o actualizar NSSM: `powershell -ExecutionPolicy Bypass -File C:\impre\install_service.ps1`. Escribe el nombre EXACTO y, si quieres restringir clientes, sus IP o redes CIDR separadas por comas. Este script instala o actualiza `PrintServer9100`, con parametros, autoarranque, dependencia de Spooler y logs. Comprueba los codigos de salida de NSSM y `sc.exe`.
6. Firewall LAN privado: `powershell -ExecutionPolicy Bypass -File C:\impre\firewall.ps1`.
7. Iniciar: `Start-Service PrintServer9100`.
8. Comprobar: `Get-Service PrintServer9100` y `Get-NetTCPConnection -LocalPort 9100 -State Listen`.
9. Si falla: `Get-Content C:\impre\stderr.log -Tail 30` y `powershell -ExecutionPolicy Bypass -File C:\impre\test_server.ps1`.

**Importante:** Si habia una tarea programada creada por `register_startup.ps1` en el paquete previo, deshabilitarla para evitar que dos procesos compitan por el puerto: `Disable-ScheduledTask -TaskName USB-TCP9100-PrintServer` (si existe). Detener tambien cualquier `py server.py ...` ejecutado manualmente antes de iniciar el servicio.

## B. Instalar la impresora en otra PC Windows (cliente)

En la PC cliente no se instala este servidor ni `pywin32`; solo se agrega una impresora de red apuntando a la PC que tiene conectada la impresora USB.

1. En la PC servidor, averigua su IPv4 con `ipconfig`. Es recomendable reservar esa direccion en DHCP para que no cambie (por ejemplo, `192.168.1.100`).
2. En la PC cliente, abre PowerShell y prueba la conexion, reemplazando la IP por la del servidor:

   ```powershell
   Test-NetConnection 192.168.1.100 -Port 9100
   ```

   Continua cuando `TcpTestSucceeded` sea `True`. Si es `False`, revisa la seccion **Solucion de problemas** antes de agregar la impresora.

3. En Windows 10/11, abre **Configuracion > Bluetooth y dispositivos > Impresoras y escaneres > Agregar dispositivo**. Espera a que termine la busqueda y selecciona **Agregar manualmente** (en algunas versiones aparece como **La impresora que deseo no esta en la lista**).
4. Selecciona **Agregar una impresora usando una direccion TCP/IP o un nombre de host** y pulsa **Siguiente**.
5. En **Tipo de dispositivo**, elige **Dispositivo TCP/IP**. Escribe la IP de la PC servidor en **Nombre de host o direccion IP** y desactiva **Consultar la impresora y seleccionar automaticamente el controlador**. Pulsa **Siguiente**.
6. Si Windows muestra **Se requiere informacion adicional acerca de puertos**, elige **Personalizado > Configuracion**. Selecciona protocolo **RAW**, escribe `9100` como numero de puerto y desmarca **Estado SNMP habilitado**. Acepta y continua.
7. Cuando Windows pida el controlador, selecciona el fabricante y modelo exactos de la impresora. Si no aparece, instala primero el controlador oficial del fabricante en la PC cliente y repite el asistente. El controlador debe generar un flujo RAW compatible con la impresora; este servidor no convierte documentos ni protocolos.
8. Asigna un nombre a la impresora y termina el asistente. Si Windows pregunta si deseas compartirla, no es necesario habilitar el uso compartido: el cliente se conecta directamente al servidor TCP 9100.
9. Imprime una pagina de prueba o desde una aplicacion. La pagina de prueba de Windows funcionara solo si el controlador produce datos compatibles con la impresora. Para impresoras ESC/POS, tambien puedes usar la prueba directa de la seccion C.

### Solucion de problemas de conexion desde la PC cliente
- Confirma que ambas PCs esten en la misma red y que la IP del servidor sea la correcta.
- En la PC servidor, comprueba `Get-Service PrintServer9100` y `Get-NetTCPConnection -LocalPort 9100 -State Listen`.
- Ejecuta de nuevo `Test-NetConnection <IP-servidor> -Port 9100` desde el cliente. La regla de firewall incluida permite TCP 9100 en redes de perfil **Privado** y desde la subred local; verifica que Windows haya clasificado la red como privada.
- Si se configuro `--allow` durante la instalacion, agrega la IP actual del cliente o una red CIDR que la incluya. Revisa `stderr.log` en la carpeta del servidor para ver conexiones rechazadas o fallos de impresion.
- Si la conexion funciona pero no sale la impresion, confirma el controlador, el formato de datos que genera y que la cola de la impresora USB imprima localmente en la PC servidor.

## C. Prueba directa ESC/POS
Si la impresora usa ESC/POS, desde un equipo con Python: `py test_client.py 192.168.1.100`.
Esto envia bytes ESC/POS directamente; no convierte PDF ni archivos Word.

## D. Configuracion y pruebas
- El servidor acepta `--allow 192.168.1.25` para una IP o `--allow 192.168.1.0/24` para una red; repite la opcion para agregar mas clientes. Sin `--allow`, cualquier cliente que pueda alcanzar el puerto puede enviar trabajos.
- `--max-workers` limita a 8 las conexiones atendidas simultaneamente por defecto. `--max-mb` y `--port` deben ser valores positivos; el puerto maximo es 65535.
- Ejecuta las pruebas unitarias (no requieren Windows ni una impresora): `py -m unittest discover -s tests -v`.
- Los pushes y pull requests ejecutan las pruebas en GitHub Actions. Para publicar una version, crea y sube una etiqueta como `v1.0.0`; el workflow crea una GitHub Release con un ZIP del proyecto despues de que pasen las pruebas.

## Limitaciones y seguridad
- Solo redes locales confiables, sin exponer el puerto 9100 a Internet. El protocolo RAW 9100 no autentica ni cifra.
- Usa `--allow` con IP o redes de clientes siempre que sea posible. La regla de firewall incluida limita el acceso a la subred local y al perfil privado, pero no sustituye la lista de permitidos del servidor.
- El puente espera hasta que el cliente cierre el sentido de escritura de la conexion TCP. Algunos drivers mantienen conexiones abiertas y no son compatibles con este esquema simple.
- El servicio debe ejecutarse bajo una cuenta que tenga permisos para imprimir en la cola USB. Si LocalSystem no la ve, configurar Log on de NSSM con una cuenta de servicio autorizada.
- El puente no traduce PCL, PostScript, PDF, Word o GDI a ESC/POS; el driver/cliente debe generar datos compatibles con la impresora.
- El limite por trabajo es de 20 MiB, el timeout de recepcion es de 30 segundos y las conexiones que excedan la capacidad se rechazan.
- Los fallos al escribir o cerrar un trabajo se registran en los logs de NSSM y se aborta el trabajo cuando es posible. TCP RAW no define una respuesta de estado compatible para el cliente; para diagnosticos, revisa `stderr.log` y la cola de impresion de Windows.

# PrintServer9100 — compartir una impresora USB por TCP/IP en Windows

Servidor Python que expone una impresora instalada en Windows a través del protocolo TCP RAW (puerto 9100, configurable). **No requiere hardware adicional**. El cliente debe enviar un formato RAW compatible con la impresora (por ejemplo, ESC/POS); el programa no convierte PDF, Word o GDI a ESC/POS.

## Requisitos

- Windows 10 u 11 en el equipo servidor y una impresora USB que ya imprima localmente.
- Python 3 y pywin32: `py -m pip install pywin32`.
- NSSM desde https://nssm.cc/download; copiar `win64\nssm.exe` a la carpeta del proyecto. NSSM no se incluye en este repositorio.
- PowerShell **como administrador** para instalar servicios y modificar el firewall.
- Red local de confianza. El servidor no proporciona autenticación ni cifrado.

## 1. Instalar en el equipo que tiene la impresora USB

1. Descargar el código (Code > Download ZIP) y extraerlo en una carpeta, por ejemplo `C:\PrintServer9100`.
2. Colocar `nssm.exe` junto a `server.py` y `install_service.ps1`.
3. Abrir **PowerShell como administrador** y comprobar los nombres de impresoras:
   
   ```powershell
   Get-Printer | Select-Object Name,PortName
   py -c "import win32print; print('pywin32 OK')"
   ```
4. Detener ejecuciones antiguas del servidor o tareas programadas que utilicen el puerto 9100.
5. Instalar/actualizar el servicio, indicando el nombre **exacto** de una impresora instalada:

   ```powershell
   cd C:\PrintServer9100
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install_service.ps1
   ```

   El instalador mostrará las impresoras y preguntará cuál utilizar. También admite parámetros para instalaciones automatizadas:

   ```powershell
   .\install_service.ps1 -PrinterName "NOMBRE_EXACTO" -ServiceName "PrintServer9100" -Port 9100
   ```

6. Habilitar el firewall de la red local **Privada** e iniciar:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\firewall.ps1
   Start-Service PrintServer9100
   Get-Service PrintServer9100
   Get-NetTCPConnection -LocalPort 9100 -State Listen
   ```

El servicio se configura con inicio automático, dependencia de Spooler, recuperación y registros en la carpeta del proyecto. `Running` y `Listen` comprueban el servicio y el puerto, **no la impresión física**.

## 2. Identificar la IP del servidor

En el equipo al que está conectada la impresora:

```powershell
ipconfig
```

Localizar la dirección IPv4 de la interfaz que se utiliza en la red local. Por ejemplo, si aparece `192.168.1.25`, ésa será la dirección que se utilizará en el cliente. Se recomienda una **reserva DHCP** para evitar cambios de IP.

## 3. Agregar la impresora en otra computadora Windows

1. Comprobar conectividad desde la computadora cliente:

   ```powershell
   Test-NetConnection DIRECCION_IP_DEL_SERVIDOR -Port 9100
   ```

   Debe indicar `TcpTestSucceeded : True`.

2. Abrir **Configuración > Impresoras y escáneres > Agregar impresora > Agregar manualmente**.
3. Elegir **Agregar mediante dirección TCP/IP o nombre de host**.
4. Escribir la IP obtenida con `ipconfig` y desactivar la consulta/detección automática.
5. Seleccionar **Personalizado > Configuración > RAW > puerto 9100**, con **SNMP desactivado**.
6. Instalar el controlador del fabricante que genere bytes RAW compatibles con la impresora y asignarle el nombre deseado.
7. Imprimir un ticket de prueba. La página de prueba estándar de Windows puede no funcionar con controladores incompatibles.

Para una impresora térmica compatible con ESC/POS también se puede enviar un ticket directo desde otro equipo con Python:

```powershell
py test_client.py DIRECCION_IP_DEL_SERVIDOR
```

## 4. Actualizar una instalación existente

1. Conservar `nssm.exe`, las credenciales del servicio y los registros.
2. Abrir PowerShell como administrador y detener el servicio.
3. Reemplazar los archivos del proyecto; ejecutar el instalador de nuevo indicando el nombre de impresora que figura en `Get-Printer`.
4. Iniciar el servicio y comprobar su estado.

```powershell
Stop-Service PrintServer9100
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install_service.ps1
Start-Service PrintServer9100
Get-Service PrintServer9100
```

El instalador **no reemplaza servicios existentes que no utilicen NSSM**. Si el servicio usa una cuenta específica, verificar que conserva permisos sobre la cola tras la actualización.

## 5. Diagnóstico

```powershell
Get-Service PrintServer9100
Get-NetTCPConnection -LocalPort 9100 -State Listen
Get-Content .\stderr.log -Tail 30
Get-Content .\stdout.log -Tail 30
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\test_server.ps1
```

- **El servicio no existe:** ejecutar `install_service.ps1` como administrador.
- **Servicio detenido:** revisar la ruta de Python, argumentos `--printer`, pywin32 y los registros.
- **No existe `Listen`:** comprobar si otro proceso utiliza el puerto 9100.
- **El cliente no conecta:** revisar IP, firewall, perfil de red y conectividad entre subredes.
- **Conecta pero no imprime:** revisar acceso de la cuenta del servicio a la cola Windows y compatibilidad RAW/ESC/POS.
- **El trabajo queda en espera:** este puente delimita el trabajo cuando el cliente cierra el sentido de escritura TCP; algunos controladores no lo hacen.

## Seguridad y limitaciones

- Limitar acceso a la red local; **no abrir TCP 9100 a Internet**.
- `firewall.ps1` limita la regla a `LocalSubnet` en perfil `Private`. Para redes con diferentes subredes, configurar explícitamente los clientes autorizados.
- El servidor acepta `--allow DIRECCION_IP` de forma repetida como lista de IP autorizadas; sin la opción, puede aceptar cualquier IP que llegue por el firewall.
- Hay un límite predeterminado de 20 MiB por trabajo y timeout de recepción de 30 segundos.
- La aceptación en el spooler de Windows no confirma que el papel se haya impreso.

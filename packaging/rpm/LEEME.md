# Publicar Wii Gamepad en COPR

COPR compila el paquete y lo sirve como repositorio de Fedora. La gente lo instala con:

```sh
sudo dnf copr enable USUARIO/wii-gamepad
sudo dnf install wii-gamepad
```

## La primera vez

1. Crea tu cuenta en <https://accounts.fedoraproject.org>. Ese nombre de usuario será el `USUARIO` del comando.
2. Entra a <https://copr.fedorainfracloud.org> con esa cuenta y crea un proyecto llamado `wii-gamepad`.
   En *Chroots* marca las versiones de Fedora con soporte, en `x86_64` y `aarch64`.
3. En el proyecto: **Builds → New Build → Upload** y sube `dist/wii-gamepad-2.0-1.fc45.src.rpm`.
4. Cuando termine en verde, pruébalo con los dos comandos de arriba. Si tienes la versión de
   `install.sh`, quítala antes con `./install.sh --uninstall` (tus perfiles se conservan).
5. En `README.md` y `README.es.md`, cambia `USUARIO` y quita las dos líneas de comentario que
   esconden la sección de Fedora.

## Para que se actualice solo (opcional)

Con estos archivos ya en GitHub: **Packages → New package → SCM**, con *Clone URL*
`https://github.com/AlexGameDev07/wii-gamepad.git`, *Spec File* `packaging/rpm/wii-gamepad.spec`,
método **make srpm** y *auto-rebuild* marcado. Luego, en **Settings → Integrations**, copia la
dirección del webhook en los ajustes del repositorio de GitHub.

## En cada versión nueva

1. Publica primero la release en GitHub: el paquete baja el código de la etiqueta `vX.Y`.
2. En `wii-gamepad.spec`: cambia `Version`, deja `Release` en 1 y agrega una entrada en `%changelog`.
3. En `packaging/linux/*.metainfo.xml` agrega la `<release>`.
4. **Al pasar de la 2.0**, quita `Patch0` del spec y borra el `.patch`: ese arreglo ya vendrá en el código.
5. Si agregas un módulo `wii_*.py` para Linux, ponlo en `%install` (y en `install.sh`).

Para generar el SRPM a mano: `make -f .copr/Makefile srpm outdir=dist` (necesita `rpm-build` y `rpmdevtools`).

Las reglas de `packaging/linux/` son las mismas que escribe `install.sh`: si cambias una, cambia la otra.

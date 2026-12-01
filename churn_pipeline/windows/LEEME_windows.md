# Correr el pipeline directo en Windows (16 hilos, 16 GB)

Dentro de la VM de Claude hay sólo 2 núcleos y 3,8 GB. En Windows se usa toda la notebook.

## 1. Instalar el entorno con uv (una sola vez)

La cátedra pide ejecutar con `uv`. Las versiones quedan fijadas en `pyproject.toml` + `uv.lock`.

```
cd "%USERPROFILE%\Desktop\modelo para competencia n2\churn_pipeline"
windows\instalar.bat
```

`instalar.bat` instala `uv` si falta y crea el entorno (`uv sync --frozen`). Todos los `.bat` corren con
`uv run --frozen python -m ...`. A mano: `uv run --frozen python -m churn.prod run config\prod.yaml`.

## Ensayo completo 2020 (como en clase)

```
windows\preparar_inputs.bat        REM arma 202001..202006 sin clase en ..\prod\input_simulado\
windows\prueba_completa_2020.bat   REM historia + catálogo, y después cada mes copiado a input\ y procesado
```

Cada CSV procesado se mueve a `..\produccion\input_procesados\` (respaldo fuera de `input\`). Al final muestra el
tiempo de cada mes desde la copia (límite 15 minutos) y si se activó la contingencia (202006).

## 2. Correr

Siempre desde la carpeta `churn_pipeline`:

```
windows\correr_escalera.bat            REM todos los pasos de la escalera que falten + informe
windows\correr_escalera.bat E6 C1      REM sólo esas variantes
windows\panel.bat                      REM abre el panel en el navegador
```

`correr_escalera.bat` usa `config\c02_ladder_win.yaml`: igual que `c02_ladder.yaml` pero con 14 hilos
(deja 2 libres para que la notebook siga usable). Los resultados quedan en `..\ladder_c02\` y el informe en
`..\ladder_c02\escalera.md`, igual que cuando corro yo: puedo leerlos y seguir desde ahí.

## Notas

- Los folds ya hechos no se repiten (se saltean si el archivo existe). Se puede cortar con Ctrl+C y retomar.
- Con 14 hilos un fold del ensamble debería bajar de ~60 s a ~10–15 s.
- Para entrenar con la base completa (sin submuestreo) cambiar `undersample: 0.1` por `undersample: 1.0` en el YAML
  (más lento y más memoria, pero entra en 16 GB).

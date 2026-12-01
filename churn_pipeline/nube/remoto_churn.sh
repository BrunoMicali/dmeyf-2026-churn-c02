# Se ejecuta DENTRO de la VM (lo manda lanzar_churn.sh): baja los zips, instala, programa el relanzamiento y lanza.
set -e
cd ~
command -v zip >/dev/null || { sudo apt-get update -qq; sudo apt-get install -y -qq unzip zip; }
if [ ! -d churn ]; then
  gcloud storage cp gs://$BUCKET/paquete_nube_listo.zip gs://$BUCKET/paquete_nube_parche.zip .
  unzip -q paquete_nube_listo.zip -d churn
  unzip -oq paquete_nube_parche.zip -d churn
  rm -f paquete_nube_listo.zip paquete_nube_parche.zip
fi
cd ~/churn
[ -x ~/venv/bin/python ] || bash churn_pipeline/nube/setup.sh
LINEA="@reboot cd ~/churn && tmux new -d -s churn 'bash churn_pipeline/nube/correr_todo.sh 2>&1 | tee -a ~/corrida.log'"
(crontab -l 2>/dev/null | grep -v correr_todo; echo "$LINEA") | crontab -
if tmux has-session -t churn 2>/dev/null; then echo "La corrida ya estaba en marcha."
else tmux new -d -s churn 'bash churn_pipeline/nube/correr_todo.sh 2>&1 | tee -a ~/corrida.log'; echo "Corrida lanzada."; fi
sleep 20; tail -5 ~/corrida.log

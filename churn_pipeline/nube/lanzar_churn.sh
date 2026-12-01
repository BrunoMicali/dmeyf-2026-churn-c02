#!/usr/bin/env bash
# Correr en Cloud Shell: crea (si falta) bucket + VM spot de 12 núcleos y lanza la corrida. Se puede volver a correr.
# Necesita remoto_churn.sh en la misma carpeta de Cloud Shell.
set -u
PROJ=${PROJ:?definí PROJ con el id de tu proyecto de Google Cloud}
ZONA=us-central1-a
BUCKET=churn-$PROJ
VM=churn
AQUI="$(cd "$(dirname "$0")" && pwd)"
gcloud config set project $PROJ >/dev/null
gcloud services enable compute.googleapis.com storage.googleapis.com
gcloud storage buckets describe gs://$BUCKET >/dev/null 2>&1 || gcloud storage buckets create gs://$BUCKET --location=us-central1
for z in paquete_nube_listo.zip paquete_nube_parche.zip; do
  if ! gcloud storage ls gs://$BUCKET/$z >/dev/null 2>&1; then
    echo; echo ">>> Falta $z en el bucket. Subilo en: https://console.cloud.google.com/storage/browser/$BUCKET?project=$PROJ"
    echo ">>> Despues volve a correr: bash ~/lanzar_churn.sh"; exit 0
  fi
done
crear () { gcloud compute instances create $VM --zone=$ZONA --machine-type=$1 \
  --provisioning-model=SPOT --instance-termination-action=STOP \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=50GB --scopes=cloud-platform; }
if ! gcloud compute instances describe $VM --zone=$ZONA >/dev/null 2>&1; then
  crear n2-custom-12-49152 || { echo ">>> 12 núcleos no entran en la cuota: pruebo con 8"; crear n2-standard-8; } || exit 1
fi
gcloud compute instances start $VM --zone=$ZONA --quiet 2>/dev/null
echo "Esperando a que la VM arranque..."
for i in $(seq 1 30); do gcloud compute ssh $VM --zone=$ZONA --quiet --command=true >/dev/null 2>&1 && break; sleep 10; done
gcloud compute ssh $VM --zone=$ZONA --quiet --command="BUCKET=$BUCKET bash -s" < "$AQUI/remoto_churn.sh"
echo; echo "Listo. Avance: gcloud compute ssh $VM --zone=$ZONA --command='tail -20 ~/corrida.log'"

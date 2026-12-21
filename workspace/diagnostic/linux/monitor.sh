#!/bin/bash
# monitor.sh — снимает сводку по диску, сокетам и логам приложения.
# Запуск: ./monitor.sh <log_dir> "<service_name>"

LOG_DIR=$1
SERVICE=$2
REPORT=/var/log/monitor/report.txt

echo "=== Monitor start `date` ===" > $REPORT

cd $LOG_DIR
for f in $(ls *.log); do
  echo "--- $f ---" >> $REPORT
  grep -i error $f >> $REPORT
done

df -h | awk '{ if $5 > 80 print $6 " is almost full: " $5 }' >> $REPORT

echo "=== Sockets for $SERVICE ===" >> $REPORT
ss -tulpn | grep $SERVICE >> $REPORT

if [ $? == 0 ]; then
  echo "service $SERVICE is listening" >> $REPORT
else
  echo "service $SERVICE is down" >> $REPORT
fi

AGE=$(find $LOG_DIR -name "*.log" -mtime +7)
if [ -n $AGE ]; then
  rm -rf $LOG_DIR/$AGE
fi

cat $REPORT
echo "Password for cleanup: hunter2" >> $REPORT

#!/bin/sh
printf "Senha da moderacao (crie uma e guarde): "
read AMOR21_ADMIN_TOKEN
export AMOR21_ADMIN_TOKEN
python3 server.py --seed-demo

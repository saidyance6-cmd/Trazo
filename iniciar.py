#!/usr/bin/env python3
"""Abre Trazo sin instalarlo:  python3 iniciar.py [archivo.pdf | archivo.xopp]"""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()      # necesario en el programa empaquetado
    from trazo.ventana import main        # aquí dentro: el proceso del PDF no carga la ventana
    sys.exit(main())

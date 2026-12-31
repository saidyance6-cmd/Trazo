import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from trazo.ventana import main
    sys.exit(main())

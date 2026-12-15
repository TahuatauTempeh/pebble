# entrypoint for launching the general-purpose pm4py desktop application

import multiprocessing
import tkinter as tk

from ui.main_window import ProcessMiningApp


def main():
    root = tk.Tk()
    ProcessMiningApp(root)
    root.mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()

"""Punto di ingresso di Audislate per Windows."""
import sys


def main(argv: list[str]) -> int:
    # Il processo di conversione è lo stesso exe con `--lavoratore`: si smista prima di caricare Qt.
    if len(argv) > 1 and argv[1] == "--lavoratore":
        from project.lavoratore import principale
        return principale(argv[2:])
    from gui import esegui
    return esegui(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

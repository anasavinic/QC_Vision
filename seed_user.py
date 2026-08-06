"""
Obsoleto: a autenticação não usa mais banco de dados.

Credenciais vêm das variáveis de ambiente:
    QC_USERNAME  (padrão: admin)
    QC_PASSWORD  (padrão: QCVision2026!)

Este script permanece apenas para não quebrar referências antigas
em docs/deploy e informa o novo fluxo.
"""

import sys


def main() -> None:
    print(
        "seed_user.py não é mais necessário.\n"
        "Configure QC_USERNAME e QC_PASSWORD (ou use os padrões admin / QCVision2026!)."
    )
    sys.exit(0)


if __name__ == "__main__":
    main()

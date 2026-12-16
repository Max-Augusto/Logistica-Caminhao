"""Remove viagens/despesas fora de dezembro/2026, com backup em tabelas.

Uso único (16/12/2026). Seguro para rodar de novo: se as tabelas de
backup ja existirem, nao faz nada. Assim, mesmo que o comando fique
temporariamente no startCommand, ele nao apaga dados novos depois.
"""
import datetime

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Q

from logistica.models import Despesa, Viagem

INICIO = datetime.date(2026, 12, 1)
FIM_EXCLUSIVO = datetime.date(2027, 1, 1)
BACKUP_VIAGEM = "backup_20261216_viagem_fora_dez2026"
BACKUP_DESPESA = "backup_20261216_despesa_fora_dez2026"
FORA = Q(data__lt=INICIO) | Q(data__gte=FIM_EXCLUSIVO)
DENTRO = Q(data__gte=INICIO, data__lt=FIM_EXCLUSIVO)


class Command(BaseCommand):
    help = "Exclui viagens e despesas fora de dezembro/2026 (com backup)."

    def handle(self, *args, **options):
        tabelas = set(connection.introspection.table_names())
        if BACKUP_VIAGEM in tabelas or BACKUP_DESPESA in tabelas:
            self.stdout.write(
                "LIMPEZA_DEZ2026: backup ja existe, nada a fazer (skip)."
            )
            return

        with transaction.atomic():
            viagens_dentro = Viagem.objects.filter(DENTRO).count()
            despesas_dentro = Despesa.objects.filter(DENTRO).count()
            viagens_fora = Viagem.objects.filter(FORA).count()
            despesas_fora = Despesa.objects.filter(FORA).count()
            self.stdout.write(
                "LIMPEZA_DEZ2026 antes: "
                f"viagens dez/2026={viagens_dentro} fora={viagens_fora}; "
                f"despesas dez/2026={despesas_dentro} fora={despesas_fora}"
            )

            with connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE TABLE {BACKUP_VIAGEM} AS "
                    "SELECT * FROM logistica_viagem "
                    "WHERE data < %s OR data >= %s",
                    [INICIO, FIM_EXCLUSIVO],
                )
                cursor.execute(
                    f"CREATE TABLE {BACKUP_DESPESA} AS "
                    "SELECT * FROM logistica_despesa "
                    "WHERE data < %s OR data >= %s",
                    [INICIO, FIM_EXCLUSIVO],
                )
                cursor.execute(f"SELECT count(*) FROM {BACKUP_VIAGEM}")
                backup_viagens = cursor.fetchone()[0]
                cursor.execute(f"SELECT count(*) FROM {BACKUP_DESPESA}")
                backup_despesas = cursor.fetchone()[0]

            if backup_viagens != viagens_fora or backup_despesas != despesas_fora:
                raise CommandError(
                    "Backup nao confere com as contagens; nada foi excluido."
                )

            # Despesas primeiro (inclui comissoes); depois as viagens.
            Despesa.objects.filter(FORA).delete()
            Viagem.objects.filter(FORA).delete()

            if Viagem.objects.filter(FORA).exists() or Despesa.objects.filter(FORA).exists():
                raise CommandError("Ainda restam registros fora de dez/2026; rollback.")
            if Viagem.objects.filter(DENTRO).count() != viagens_dentro:
                raise CommandError("Contagem de viagens de dez/2026 mudou; rollback.")
            if Despesa.objects.filter(DENTRO).count() != despesas_dentro:
                raise CommandError("Contagem de despesas de dez/2026 mudou; rollback.")

            self.stdout.write(
                "LIMPEZA_DEZ2026 depois: "
                f"viagens dez/2026={viagens_dentro} excluidas={viagens_fora}; "
                f"despesas dez/2026={despesas_dentro} excluidas={despesas_fora}; "
                f"backups={BACKUP_VIAGEM},{BACKUP_DESPESA}"
            )

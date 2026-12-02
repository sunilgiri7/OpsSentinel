from django.core.management.base import BaseCommand

from ai_gateway import gateway


class Command(BaseCommand):
    help = "Show the AI configuration from the environment (key masked) and optionally make one test call."

    def add_arguments(self, parser):
        parser.add_argument("--test", action="store_true", help="Send one tiny request to the provider.")

    def handle(self, *args, test=False, **options):
        info = gateway.describe()
        for key in ("model", "provider", "key", "key_source", "api_base", "daily_calls_per_workspace"):
            self.stdout.write(f"{key:<26} {info[key] if info[key] not in (None, '') else '-'}")
        if info["problems"]:
            for code, message in info["problems"]:
                self.stdout.write(self.style.ERROR(f"{code}: {message}"))
            return
        self.stdout.write(self.style.SUCCESS("Configuration looks valid."))
        if test:
            try:
                result = gateway.ping()
            except gateway.GatewayError as exc:
                self.stdout.write(self.style.ERROR(f"Test call failed ({exc.code}): {exc.message}"))
                return
            self.stdout.write(self.style.SUCCESS(f"Test call succeeded in {result['latency_ms']} ms."))

from datetime import date
import re

from django.core.exceptions import ValidationError
from django.utils.translation import to_language
from django.conf.locale import LANG_INFO


# ISO 4217 alpha-3 codes from the distro iso-codes dataset.
CURRENCIES = frozenset("""
AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BOV BRL BSD
BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY COP COU CRC CUC CUP CVE CZK DJF DKK DOP
DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HRK HTG HUF IDR ILS
INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD
MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR
PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS
SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU UYW
UZS VED VES VND VUV WST XAF XAG XAU XBA XBB XBC XBD XCD XDR XOF XPD XPF XPT XSU XTS XUA
XXX YER ZAR ZMW ZWL
""".split())


def validate_defaults(currency, locale, calendar, notifications):
    if not isinstance(currency, str) or currency not in CURRENCIES:
        raise ValidationError("Unknown currency.")
    if not isinstance(locale, str) or not re.fullmatch(r"[a-z]{2,3}(-[A-Z]{2})?", locale):
        raise ValidationError("Enter a supported language or language-region code.")
    if to_language(locale.split("-")[0]) not in LANG_INFO:
        raise ValidationError("Unknown language.")
    if not isinstance(calendar, dict) or calendar.keys() - {"weekdays", "holidays"}:
        raise ValidationError("Invalid working calendar.")
    days = calendar.get("weekdays", [])
    holidays = calendar.get("holidays", [])
    if not isinstance(days, list) or any(type(day) is not int or not 1 <= day <= 7 for day in days):
        raise ValidationError("Weekdays must be ISO weekday numbers from 1 to 7.")
    if len(set(days)) != len(days) or not isinstance(holidays, list) or len(holidays) > 366:
        raise ValidationError("Invalid working days or holidays.")
    try:
        for holiday in holidays:
            date.fromisoformat(holiday)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Invalid holiday date.") from exc
    if not isinstance(notifications, dict) or notifications.keys() - {"weekly_digest", "quiet_hours"}:
        raise ValidationError("Invalid notification policy.")
    if type(notifications.get("weekly_digest", False)) is not bool:
        raise ValidationError("Weekly digest must be a boolean.")
    if "quiet_hours" in notifications:
        hours = notifications["quiet_hours"]
        if not isinstance(hours, dict) or set(hours) != {"start", "end"}:
            raise ValidationError("Provide start and end times for quiet hours.")
        for value in hours.values():
            if not isinstance(value, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
                raise ValidationError("Use 24-hour HH:MM for quiet hours.")

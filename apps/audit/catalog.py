"""Fixed event vocabulary. Descriptions never come from submitted form values."""

from django.db import models


class Action(models.TextChoices):
    JOURNAL_STARTED = "journal_started", "Rozpoczęcie dziennika"
    LOGIN = "login", "Logowanie"
    LIMITED_LOGIN = "limited_login", "Ograniczony kontekst logowania"
    LOGOUT = "logout", "Wylogowanie"
    SESSION_ENDED = "session_ended", "Zakończenie sesji"
    ACCOUNT_LOCKED = "account_locked", "Czasowa blokada logowania"
    IP_LOCKED = "ip_locked", "Czasowa blokada IP"
    LOGIN_BLOCKED = "login_blocked", "Odmowa podczas blokady"
    CAPTCHA_REJECTED = "captcha_rejected", "Odmowa CAPTCHA"
    HONEYPOT = "honeypot", "Pułapka formularza"
    CANARY_USED = "canary_used", "Użycie konta-pułapki"
    PASSWORD_CHANGE = "password_change", "Zmiana hasła"
    CREDENTIAL_ISSUED = "credential_issued", "Wydanie poświadczenia"
    ACCOUNT_CREATED = "account_created", "Utworzenie konta"
    ACCOUNT_EDITED = "account_edited", "Edycja konta"
    ACCOUNT_BLOCKED = "account_blocked", "Blokada administracyjna konta"
    ACCOUNT_UNBLOCKED = "account_unblocked", "Odblokowanie konta"
    ACCOUNT_DELETED = "account_deleted", "Usunięcie konta"
    ROLE_CHANGED = "role_changed", "Zmiana roli"
    SETTINGS_CHANGED = "settings_changed", "Zmiana ustawień bezpieczeństwa"
    ACCESS_DENIED = "access_denied", "Odmowa dostępu"
    ADMIN_INITIALIZED = "admin_initialized", "Inicjalizacja administratora"
    ADMIN_RECOVERED = "admin_recovered", "Odzyskanie administratora"
    CANARY_REGISTERED = "canary_registered", "Rejestracja pułapki"
    JOURNAL_VIEWED = "journal_viewed", "Odczyt dziennika"
    JOURNAL_EXPORTED = "journal_exported", "Eksport dziennika"
    INTEGRITY_CHECKED = "integrity_checked", "Kontrola integralności"
    ALERT = "alert", "Alert bezpieczeństwa"


class Result(models.TextChoices):
    SUCCESS = "success", "Sukces"
    FAILURE = "failure", "Błąd"


class ActorKind(models.TextChoices):
    USER = "user", "Użytkownik"
    ANONYMOUS = "anonymous", "Anonimowy"
    SYSTEM = "system", "System lub lokalny operator"


class IPStatus(models.TextChoices):
    KNOWN = "known", "Adres poprawny"
    MISSING = "missing", "Brak adresu"
    INVALID = "invalid", "Adres niepoprawny"
    LOCAL = "local", "Lokalny operator"


class Scope(models.TextChoices):
    NONE = "", "Brak kontekstu"
    FULL = "full", "Pełny"
    INITIAL = "INITIAL", "Pierwsza zmiana hasła"
    RESET = "RESET", "Zmiana po resecie"
    EXPIRED = "EXPIRED", "Zmiana wygasłego hasła"


class Reason(models.TextChoices):
    ACCEPTED = "accepted", "Operacja zatwierdzona"
    INITIALIZED = "initialized", "Początek nowej historii audytu"
    INVALID_CREDENTIALS = "invalid_credentials", "Nieprawidłowe poświadczenia"
    FORM_INVALID = "form_invalid", "Niepoprawne pola formularza"
    POLICY_REJECTED = "policy_rejected", "Niespełnione zasady hasła"
    OLD_SECRET_INVALID = "old_secret_invalid", "Nieprawidłowe poprzednie hasło"
    CAPTCHA_INVALID = "captcha_invalid", "Niepoprawne wyzwanie CAPTCHA"
    CAPTCHA_UNAVAILABLE = "captcha_unavailable", "Niedostępna weryfikacja CAPTCHA"
    HONEYPOT = "honeypot", "Wypełniona pułapka formularza"
    ACCOUNT_DISABLED = "account_disabled", "Konto nieaktywne"
    ACCOUNT_DELETED = "account_deleted", "Konto usunięte"
    ACCOUNT_LOCKED = "account_locked", "Aktywna blokada konta"
    IP_LOCKED = "ip_locked", "Aktywna blokada IP"
    INVALID_ADDRESS = "invalid_address", "Brak poprawnego adresu klienta"
    IDLE_EXPIRED = "idle_expired", "Przekroczony czas bezczynności"
    SESSION_REVOKED = "session_revoked", "Kontekst dostępu unieważniony"
    EXPLICIT_LOGOUT = "explicit_logout", "Wylogowanie przez użytkownika"
    FORBIDDEN = "forbidden", "Brak wymaganych uprawnień"
    CONFLICT = "conflict", "Stan zmieniony przez równoległą operację"
    VALIDATION_REJECTED = "validation_rejected", "Odrzucona walidacja operacji"
    INTEGRITY_MISMATCH = "integrity_mismatch", "Wykryta ingerencja w dziennik"
    INTEGRITY_UNKNOWN = "integrity_unknown", "Integralność niepotwierdzona"
    THRESHOLD = "threshold", "Osiągnięty próg reguły detekcji"
    OPERATOR = "operator", "Operacja lokalnego operatora"


class Resource(models.TextChoices):
    ACCOUNTS = "accounts", "Konta"
    SETTINGS = "settings", "Ustawienia"
    DOCUMENTS = "documents", "Dokumenty"
    SESSION = "session", "Kontekst dostępu"
    DASHBOARD = "dashboard", "Pulpit"
    PASSWORD = "password", "Zmiana hasła"
    AUDIT = "audit", "Dziennik"


class Operation(models.TextChoices):
    ACCESS = "access", "Dostęp"
    VIEW = "view", "Odczyt"
    LIST = "list", "Lista"
    CREATE = "create", "Utworzenie"
    EDIT = "edit", "Edycja"
    BLOCK = "block", "Blokada"
    UNBLOCK = "unblock", "Odblokowanie"
    DELETE = "delete", "Usunięcie"
    RESET = "reset", "Reset"
    PUBLISH = "publish", "Publikacja"
    WITHDRAW = "withdraw", "Wycofanie"
    EXPORT = "export", "Eksport"
    VERIFY = "verify", "Weryfikacja"
    CHANGE = "change", "Zmiana"

"""
BANK MANAGEMENT SYSTEM
Tkinter GUI bank management application with employee roles, inline validation and SQLite persistence.

Features:
- Automatically generated unique 11-digit account numbers
- SQLite persistence (accounts, transactions and employees)
- Decimal-based money calculations
- Create, view, search, update, deposit, withdraw, transfer, statement
- Account summaries and transaction audit log
- Validation for all user inputs
- Configurable limits and confirmation before transfers

Run: python bank_management_system.py
Python: 3.10+ (uses match/case)
"""

from __future__ import annotations

import json
import sqlite3
import sys
import os
import re
import secrets
import tempfile
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DB_FILE = APP_DIR / "bank_management.db"

# Change these limits if required by your assignment.
ACCOUNT_NUMBER_LENGTH = 11
MIN_OPENING_BALANCE = Decimal("500.00")
MAX_BALANCE = Decimal("999999999999.99")
MAX_TRANSACTION = Decimal("1000000.00")
CURRENCY = "INR"
MONEY_QUANTUM = Decimal("0.01")

# Demonstration employee accounts. Fresh SQLite databases are seeded with these four users.
# Passwords are stored as SHA-256 hashes (demo credentials; change before real deployment).
import hashlib
DEFAULT_EMPLOYEES = {
    "EMP001": {"name": "Akriti Sharma", "role": "Account Officer", "permissions": {"create", "update", "details"}, "password_hash": hashlib.sha256(b"Acc@123").hexdigest(), "active": True},
    "EMP002": {"name": "Sonali Das", "role": "Cashier", "permissions": {"deposit", "withdraw", "details"}, "password_hash": hashlib.sha256(b"Cash@123").hexdigest(), "active": True},
    "EMP003": {"name": "Dibyaranjan Jena", "role": "Transfer Officer", "permissions": {"transfer", "statement", "details"}, "password_hash": hashlib.sha256(b"Trans@123").hexdigest(), "active": True},
    "EMP004": {"name": "Mansa Ray", "role": "Branch Manager", "permissions": {"create", "update", "deposit", "withdraw", "transfer", "statement", "close", "details", "view", "manage_employees"}, "password_hash": hashlib.sha256(b"Mgr@123").hexdigest(), "active": True},
}
EMPLOYEES = {}

def get_connection():
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def initialize_database():
    with get_connection() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS accounts (
            account_number TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL, balance TEXT NOT NULL, created_at TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL,
            account_number TEXT, amount TEXT, balance_after TEXT, details TEXT NOT NULL DEFAULT '')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS employees (
            employee_id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
            permissions TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)))""")
        count = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        if count == 0:
            for emp_id, rec in DEFAULT_EMPLOYEES.items():
                conn.execute("INSERT INTO employees VALUES (?,?,?,?,?,?)",
                    (emp_id, rec["name"], rec["role"], json.dumps(sorted(rec["permissions"])), rec["password_hash"], 1))

def load_employee_records():
    EMPLOYEES.clear()
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM employees ORDER BY employee_id").fetchall()
    for row in rows:
        EMPLOYEES[row["employee_id"]] = {"name": row["name"], "role": row["role"],
            "permissions": set(json.loads(row["permissions"])), "password_hash": row["password_hash"],
            "active": bool(row["active"])}

def save_employee_records():
    with get_connection() as conn:
        for emp_id, rec in EMPLOYEES.items():
            conn.execute("""INSERT INTO employees VALUES (?,?,?,?,?,?)
                ON CONFLICT(employee_id) DO UPDATE SET name=excluded.name, role=excluded.role,
                permissions=excluded.permissions, password_hash=excluded.password_hash, active=excluded.active""",
                (emp_id, rec["name"], rec["role"], json.dumps(sorted(rec.get("permissions", set()))),
                 rec["password_hash"], int(rec.get("active", True))))

initialize_database()
load_employee_records()

ROLE_PERMISSIONS = {
    "Account Officer": {"create", "update", "details"},
    "Cashier": {"deposit", "withdraw", "details"},
    "Transfer Officer": {"transfer", "statement", "details"},
}


def now_text() -> str:
    """Return a local timestamp suitable for display and audit records."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def money_text(amount: Decimal) -> str:
    """Format an amount consistently to two decimal places."""
    return f"₹{amount:,.2f}"


def parse_money(raw: str, *, allow_zero: bool = False) -> Decimal:
    """
    Parse a monetary input safely.
    Rejects NaN, Infinity, negative values, too many decimal places,
    zero when not allowed, and values beyond the configured transaction limit.
    """
    value_text = raw.strip().replace(",", "")
    if not value_text:
        raise ValueError("Amount cannot be empty.")
    if re.fullmatch(r"-\d+(?:\.\d{1,2})?", value_text):
        raise ValueError("Enter a valid amount. Negative values cannot be deposited or withdrawn.")
    if not re.fullmatch(r"(?:\d+)(?:\.\d{1,2})?", value_text):
        raise ValueError("Enter a valid amount with at most 2 decimal places (e.g. 1250.50).")

    try:
        amount = Decimal(value_text).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid monetary amount.") from None

    if not amount.is_finite():
        raise ValueError("Amount must be a finite number.")
    if amount < 0 or (amount == 0 and not allow_zero):
        raise ValueError("Amount must be greater than zero.")
    if amount > MAX_TRANSACTION:
        raise ValueError(f"Single transaction limit is {money_text(MAX_TRANSACTION)}.")
    return amount


def validate_name(raw: str) -> str:
    name = " ".join(raw.strip().split())
    if not name:
        raise ValueError("Name cannot be empty.")
    if len(name) < 5 or len(name) > 80:
        raise ValueError("Enter your full name (at least 5 characters), including your surname.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", name):
        raise ValueError("Use English letters, spaces, apostrophes, periods, or hyphens only.")
    parts = [part for part in re.split(r"[ .'-]+", name) if part]
    if len(parts) < 2 or any(len(part) < 2 for part in parts):
        raise ValueError("Enter both first name and surname. Each name part must contain at least 2 letters.")
    if not all(re.fullmatch(r"[A-Za-z]+", part) for part in parts):
        raise ValueError("Each name part must contain letters.")
    return name


def validate_phone(raw: str) -> str:
    # Accept 10-digit Indian mobile numbers, optionally prefixed by +91.
    value = re.sub(r"[\s-]", "", raw.strip())
    if value.startswith("+91"):
        value = value[3:]
    if not re.fullmatch(r"[6-9]\d{9}", value):
        raise ValueError("Enter a valid 10-digit Indian mobile number (optionally with +91).")
    return value


def validate_email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
        email,
    ):
        raise ValueError("Enter a valid email address (e.g. user@example.com).")
    return email


def validate_account_number(raw: str) -> str:
    value = raw.strip()
    if not re.fullmatch(rf"\d{{{ACCOUNT_NUMBER_LENGTH}}}", value):
        raise ValueError(f"Account number must contain exactly {ACCOUNT_NUMBER_LENGTH} digits.")
    return value


def prompt_value(prompt: str, validator, *, optional: bool = False):
    """Prompt repeatedly until a validator accepts the value."""
    while True:
        raw = input(prompt).strip()
        if optional and not raw:
            return None
        try:
            return validator(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")


def prompt_choice(prompt: str, valid_choices: set[str]) -> str:
    while True:
        choice = input(prompt).strip()
        if choice in valid_choices:
            return choice
        print(f"Please choose one of: {', '.join(sorted(valid_choices))}.")


def confirm(prompt: str) -> bool:
    """Require an explicit yes/no response."""
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please enter y/yes or n/no.")


class Bank:
    def __init__(self, data_file: Path = DB_FILE):
        self.data_file = data_file
        self.accounts: dict[str, dict[str, Any]] = {}
        self.transactions: list[dict[str, Any]] = []
        self.storage_safe = True
        self.load_data()

    @staticmethod
    def _new_account_number(existing: set[str]) -> str:
        """Generate a unique 11-digit string, preserving any leading zero."""
        for _ in range(1000):
            candidate = f"{secrets.randbelow(10 ** ACCOUNT_NUMBER_LENGTH):0{ACCOUNT_NUMBER_LENGTH}d}"
            if candidate not in existing:
                return candidate
        raise RuntimeError("Could not generate a unique account number. Please try again.")

    def load_data(self) -> None:
        """Load accounts and transaction history from the SQLite database."""
        try:
            with get_connection() as conn:
                account_rows = conn.execute("SELECT * FROM accounts").fetchall()
                tx_rows = conn.execute("SELECT * FROM transactions ORDER BY rowid").fetchall()
            self.accounts = {row["account_number"]: {
                "account_number": row["account_number"], "name": row["name"], "phone": row["phone"],
                "email": row["email"], "balance": row["balance"], "created_at": row["created_at"],
                "active": bool(row["active"])} for row in account_rows}
            self.transactions = [dict(row) for row in tx_rows]
            self.storage_safe = True
        except sqlite3.Error as exc:
            print(f"Database could not be opened safely: {exc}")
            self.accounts, self.transactions = {}, []
            self.storage_safe = False

    @staticmethod
    def _validate_loaded_data(payload: Any) -> None:
        # Retained for compatibility with the existing validation model.
        if not isinstance(payload, dict):
            raise ValueError("Invalid data payload.")

    def save_data(self) -> None:
        """Persist the in-memory bank model atomically using one SQLite transaction."""
        if not self.storage_safe:
            raise RuntimeError("Database is in recovery mode; changes are disabled.")
        try:
            with get_connection() as conn:
                conn.execute("DELETE FROM accounts")
                conn.execute("DELETE FROM transactions")
                conn.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)", [
                    (a["account_number"], a["name"], a["phone"], a["email"], str(a["balance"]),
                     a["created_at"], int(bool(a["active"]))) for a in self.accounts.values()])
                conn.executemany("INSERT INTO transactions VALUES (?,?,?,?,?,?,?)", [
                    (t["transaction_id"], t["timestamp"], t["action"], t.get("account_number"),
                     t.get("amount"), t.get("balance_after"), t.get("details", "")) for t in self.transactions])
        except sqlite3.Error as exc:
            raise RuntimeError(f"Could not save bank data to SQLite: {exc}") from exc

    def _record(self, action: str, account_number: str | None = None,
                amount: Decimal | None = None, balance_after: Decimal | None = None,
                details: str = "") -> None:
        entry = {
            "transaction_id": uuid.uuid4().hex.upper(),
            "timestamp": now_text(),
            "action": action,
            "account_number": account_number,
            "amount": str(amount.quantize(MONEY_QUANTUM)) if amount is not None else None,
            "balance_after": str(balance_after.quantize(MONEY_QUANTUM)) if balance_after is not None else None,
            "details": details,
        }
        self.transactions.append(entry)

    def _commit(self) -> bool:
        try:
            self.save_data()
            return True
        except RuntimeError as exc:
            print(f"\nERROR: {exc}")
            print("The operation may exist only in memory. Please resolve the storage problem before continuing.")
            return False

    def _get_account(self, account_number: str, *, active_only: bool = True) -> dict[str, Any] | None:
        account = self.accounts.get(account_number)
        if account is None:
            return None
        if active_only and not account["active"]:
            return None
        return account

    def _ask_account_number(self, prompt: str = "Enter 11-digit account number: ") -> str:
        return prompt_value(prompt, validate_account_number)

    def _ask_amount(self, prompt: str) -> Decimal:
        return prompt_value(prompt, parse_money)

    def create_account(self) -> None:
        print("\n--- CREATE ACCOUNT ---")
        name = prompt_value("Full name: ", validate_name)
        phone = prompt_value("Mobile number: ", validate_phone)
        if any(a.get("phone") == phone for a in self.accounts.values()):
            print("This phone number is already registered. Use a unique phone number.")
            return
        email = prompt_value("Email address: ", validate_email)

        while True:
            raw = input(f"Opening deposit (minimum {money_text(MIN_OPENING_BALANCE)}): ").strip()
            try:
                opening = parse_money(raw)
                if opening < MIN_OPENING_BALANCE:
                    print(f"Opening deposit must be at least {money_text(MIN_OPENING_BALANCE)}.")
                    continue
                if opening > MAX_BALANCE:
                    print(f"Maximum account balance is {money_text(MAX_BALANCE)}.")
                    continue
                break
            except ValueError as exc:
                print(f"Invalid input: {exc}")

        number = self._new_account_number(set(self.accounts))
        account = {
            "account_number": number,
            "name": name,
            "phone": phone,
            "email": email,
            "balance": str(opening),
            "created_at": now_text(),
            "active": True,
        }
        self.accounts[number] = account
        self._record("ACCOUNT_CREATED", number, opening, opening, "Opening deposit")
        if not self._commit():
            self.accounts.pop(number, None)
            self.transactions.pop()
            print("Account creation was rolled back in memory.")
            return

        print("\nAccount created successfully.")
        print(f"Account number : {number}")
        print(f"Account holder : {name}")
        print(f"Opening balance: {money_text(opening)}")
        print("Please keep your account number safe.")

    def display_account(self) -> None:
        print("\n--- ACCOUNT DETAILS ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found. Check the account number and try again.")
            return
        self._print_account(account)
        self._record("ACCOUNT_VIEWED", number, balance_after=Decimal(account["balance"]))
        self._commit()

    @staticmethod
    def _print_account(account: dict[str, Any]) -> None:
        print("-" * 45)
        print(f"Account number : {account['account_number']}")
        print(f"Account holder : {account['name']}")
        print(f"Mobile number  : {account['phone']}")
        print(f"Email address  : {account['email']}")
        print(f"Balance        : {money_text(Decimal(account['balance']))}")
        print(f"Created at     : {account['created_at']}")
        print(f"Status         : {'Active' if account['active'] else 'Closed'}")
        print("-" * 45)

    def search_accounts(self) -> None:
        print("\n--- SEARCH ACCOUNTS ---")
        print("1. Account number\n2. Name\n3. Mobile number\n4. Email")
        choice = prompt_choice("Choose search type: ", {"1", "2", "3", "4"})
        query = input("Enter search value: ").strip()
        if not query:
            print("Search value cannot be empty.")
            return

        matches = []
        for account in self.accounts.values():
            if not account["active"]:
                continue
            if choice == "1" and account["account_number"] == query:
                matches.append(account)
            elif choice == "2" and query.casefold() in account["name"].casefold():
                matches.append(account)
            elif choice == "3" and re.sub(r"\D", "", query) == account["phone"]:
                matches.append(account)
            elif choice == "4" and query.casefold() in account["email"].casefold():
                matches.append(account)

        if not matches:
            print("No matching active accounts found.")
            return
        print(f"\nFound {len(matches)} account(s):")
        for account in matches:
            self._print_account(account)

    def update_account(self) -> None:
        print("\n--- UPDATE ACCOUNT DETAILS ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found.")
            return

        print("Leave a field blank to keep its current value.")
        try:
            raw_name = input(f"Name [{account['name']}]: ").strip()
            raw_phone = input(f"Mobile [{account['phone']}]: ").strip()
            raw_email = input(f"Email [{account['email']}]: ").strip()
            new_name = validate_name(raw_name) if raw_name else account["name"]
            new_phone = validate_phone(raw_phone) if raw_phone else account["phone"]
            if any(a["account_number"] != number and a.get("phone") == new_phone for a in self.accounts.values()):
                raise ValueError("This phone number is already registered to another account.")
            new_email = validate_email(raw_email) if raw_email else account["email"]
        except ValueError as exc:
            print(f"Update cancelled: {exc}")
            return

        if (new_name, new_phone, new_email) == (
            account["name"], account["phone"], account["email"]
        ):
            print("No changes were made.")
            return

        old = (account["name"], account["phone"], account["email"])
        account["name"], account["phone"], account["email"] = new_name, new_phone, new_email
        self._record("ACCOUNT_UPDATED", number, details="Customer details updated")
        if not self._commit():
            account["name"], account["phone"], account["email"] = old
            self.transactions.pop()
            return
        print("Account details updated successfully.")

    def deposit(self) -> None:
        print("\n--- DEPOSIT ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found.")
            return
        amount = self._ask_amount("Deposit amount: ")
        old_balance = Decimal(account["balance"])
        new_balance = old_balance + amount
        if new_balance > MAX_BALANCE:
            print(f"Deposit rejected. Maximum account balance is {money_text(MAX_BALANCE)}.")
            return
        if not confirm(f"Confirm deposit of {money_text(amount)} into account {number}?"):
            print("Deposit cancelled.")
            return

        account["balance"] = str(new_balance)
        self._record("DEPOSIT", number, amount, new_balance)
        if not self._commit():
            account["balance"] = str(old_balance)
            self.transactions.pop()
            return
        print(f"Deposit successful. New balance: {money_text(new_balance)}")

    def withdraw(self) -> None:
        print("\n--- WITHDRAW ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found.")
            return
        amount = self._ask_amount("Withdrawal amount: ")
        old_balance = Decimal(account["balance"])
        if amount > old_balance:
            print(f"Insufficient funds. Available balance: {money_text(old_balance)}.")
            return
        if not confirm(f"Confirm withdrawal of {money_text(amount)} from account {number}?"):
            print("Withdrawal cancelled.")
            return

        new_balance = old_balance - amount
        account["balance"] = str(new_balance)
        self._record("WITHDRAWAL", number, amount, new_balance)
        if not self._commit():
            account["balance"] = str(old_balance)
            self.transactions.pop()
            return
        print(f"Withdrawal successful. New balance: {money_text(new_balance)}")

    def transfer(self) -> None:
        print("\n--- TRANSFER FUNDS ---")
        source_number = self._ask_account_number("From account number: ")
        source = self._get_account(source_number)
        if not source:
            print("Source active account not found.")
            return
        target_number = self._ask_account_number("To account number: ")
        if source_number == target_number:
            print("Transfer rejected: source and destination accounts must be different.")
            return
        target = self._get_account(target_number)
        if not target:
            print("Destination active account not found.")
            return

        amount = self._ask_amount("Transfer amount: ")
        source_old = Decimal(source["balance"])
        target_old = Decimal(target["balance"])
        if amount > source_old:
            print(f"Insufficient funds. Available balance: {money_text(source_old)}.")
            return
        if target_old + amount > MAX_BALANCE:
            print(f"Transfer rejected: destination balance cannot exceed {money_text(MAX_BALANCE)}.")
            return
        print(f"\nFrom: {source['name']} ({source_number})")
        print(f"To  : {target['name']} ({target_number})")
        print(f"Amount: {money_text(amount)}")
        if not confirm("Confirm this transfer"):
            print("Transfer cancelled.")
            return

        # Both balances are changed and persisted together in a single SQLite transaction.
        source["balance"] = str(source_old - amount)
        target["balance"] = str(target_old + amount)
        transfer_id = uuid.uuid4().hex.upper()
        self._record("TRANSFER_OUT", source_number, amount, source_old - amount,
                     f"Transfer to {target_number}; transfer_id={transfer_id}")
        self._record("TRANSFER_IN", target_number, amount, target_old + amount,
                     f"Transfer from {source_number}; transfer_id={transfer_id}")
        if not self._commit():
            source["balance"], target["balance"] = str(source_old), str(target_old)
            self.transactions = self.transactions[:-2]
            return
        print(f"Transfer successful. Reference: {transfer_id}")
        print(f"Your new balance: {money_text(source_old - amount)}")

    def check_balance(self) -> None:
        print("\n--- CHECK BALANCE ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found.")
            return
        balance = Decimal(account["balance"])
        print(f"Account holder: {account['name']}")
        print(f"Available balance: {money_text(balance)}")
        self._record("BALANCE_CHECKED", number, balance_after=balance)
        self._commit()

    def transaction_history(self) -> None:
        print("\n--- TRANSACTION HISTORY / STATEMENT ---")
        number = self._ask_account_number()
        account = self._get_account(number, active_only=False)
        if not account:
            print("Account not found.")
            return
        rows = [tx for tx in self.transactions if tx.get("account_number") == number]
        if not rows:
            print("No transaction history available for this account.")
            return
        rows.sort(key=lambda tx: tx["timestamp"])
        print(f"Statement for {account['name']} | Account: {number}")
        print("-" * 100)
        print(f"{'Timestamp':25} {'Action':18} {'Amount':>15} {'Balance after':>17}  Reference")
        print("-" * 100)
        for tx in rows:
            amount = money_text(Decimal(tx["amount"])) if tx.get("amount") is not None else "-"
            balance = money_text(Decimal(tx["balance_after"])) if tx.get("balance_after") is not None else "-"
            print(f"{tx['timestamp'][:25]:25} {tx['action'][:18]:18} {amount:>15} {balance:>17}  {tx['transaction_id'][:12]}")
            if tx.get("details"):
                print(f"    {tx['details']}")
        print("-" * 100)

    def display_all_accounts(self) -> None:
        print("\n--- ALL ACTIVE ACCOUNTS ---")
        active = [a for a in self.accounts.values() if a["active"]]
        if not active:
            print("No active accounts available.")
            return
        total = Decimal("0.00")
        print(f"{'No.':<5}{'Account Number':<16}{'Account Holder':<28}{'Balance':>18}")
        print("-" * 67)
        for index, account in enumerate(sorted(active, key=lambda a: a["name"].casefold()), start=1):
            balance = Decimal(account["balance"])
            total += balance
            print(f"{index:<5}{account['account_number']:<16}{account['name'][:26]:<28}{money_text(balance):>18}")
        print("-" * 67)
        print(f"Active accounts: {len(active)}")
        print(f"Total customer deposits: {money_text(total)}")
        print("Note: This is an educational summary, not a bank's audited financial statement.")

    def close_account(self) -> None:
        print("\n--- CLOSE ACCOUNT ---")
        number = self._ask_account_number()
        account = self._get_account(number)
        if not account:
            print("Active account not found.")
            return
        balance = Decimal(account["balance"])
        if balance != Decimal("0.00"):
            print(f"Account cannot be closed while balance is {money_text(balance)}.")
            print("Withdraw or transfer the remaining funds first.")
            return
        if not confirm(f"Close account {number} belonging to {account['name']}?"):
            print("Account closure cancelled.")
            return

        account["active"] = False
        self._record("ACCOUNT_CLOSED", number, balance_after=balance)
        if not self._commit():
            account["active"] = True
            self.transactions.pop()
            return
        print("Account closed. The account record is retained for audit history.")

    def menu(self) -> None:
        options = {
            "1": ("Create account", self.create_account),
            "2": ("Display account", self.display_account),
            "3": ("Deposit money", self.deposit),
            "4": ("Withdraw money", self.withdraw),
            "5": ("Check balance", self.check_balance),
            "6": ("Display all accounts / summary", self.display_all_accounts),
            "7": ("Search accounts", self.search_accounts),
            "8": ("Update account details", self.update_account),
            "9": ("Transfer funds", self.transfer),
            "10": ("Transaction history / statement", self.transaction_history),
            "11": ("Close account", self.close_account),
        }

        while True:
            print("\n" + "=" * 48)
            print("             BANK MANAGEMENT SYSTEM")
            print("=" * 48)
            for key, (label, _) in options.items():
                print(f"{key:>2}. {label}")
            print(" 0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Thank you for using the Bank Management System.")
                break
            selected = options.get(choice)
            if not selected:
                print("Invalid choice. Enter a listed menu number.")
                continue
            try:
                selected[1]()
            except (KeyboardInterrupt, EOFError):
                print("\nOperation interrupted. Returning to the main menu.")
            except Exception as exc:
                # Prevent an unexpected operation error from killing the whole console app.
                print(f"An unexpected error occurred: {exc}")
                print("No further action was taken by this menu handler.")
            input("\nPress Enter to return to the main menu...")


def main() -> None:
    print("Welcome to the Bank Management System")
    try:
        Bank().menu()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram closed safely.")


class BankGUI:
    """Tkinter desktop UI for the original Bank data model and transaction rules."""
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk, messagebox
        self.tk, self.ttk, self.messagebox = tk, ttk, messagebox
        self.root = root
        self.root.title("Bank Management System")
        # Fit the initial window to the usable screen size. A 15-inch display
        # may expose fewer Tk pixels because of Windows display scaling.
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(1360, max(900, screen_w - 50))
        win_h = min(820, max(560, screen_h - 90))
        self.compact_ui = screen_w < 1450 or screen_h < 850
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.minsize(min(980, win_w), min(600, win_h))
        self.root.configure(bg="#f3f6fb")
        self.bank = Bank()
        self.selected_number = None
        self.employee_id = None
        self.employee = None
        self._style()
        self._show_login()
        if not self.bank.storage_safe:
            messagebox.showerror("Data recovery mode", "Existing data could not be validated. Changes are disabled to protect your records. Check the SQLite database file and restore a backup if available.")

    def _show_login(self):
        """Responsive employee login screen with full-width, resizable fields."""
        for child in self.root.winfo_children():
            child.destroy()

        BG = "#edf2f8"
        NAVY = "#142847"
        MUTED = "#66758b"
        ACCENT = "#2563eb"
        self.root.configure(bg=BG)

        # Centered card; its width follows the window while remaining bounded.
        panel = self.tk.Frame(
            self.root, bg="white", padx=48, pady=38,
            highlightbackground="#d8e2ef", highlightthickness=1
        )
        panel.place(relx=0.5, rely=0.5, anchor="center")

        def resize_login_card(_event=None):
            available = max(420, self.root.winfo_width() - 72)
            card_width = min(680, available)
            panel.place_configure(width=card_width)
        self.root.bind("<Configure>", resize_login_card, add="+")
        self.root.after_idle(resize_login_card)

        # Brand and heading
        self.tk.Label(
            panel, text="BANK MANAGEMENT SYSTEM", bg="white", fg=NAVY,
            font=("Segoe UI", 24, "bold"), anchor="center"
        ).pack(fill="x", pady=(0, 7))
        self.tk.Label(
            panel, text="EMPLOYEE SECURE LOGIN", bg="white", fg=MUTED,
            font=("Segoe UI", 12, "bold")
        ).pack(pady=(0, 9))
        self.tk.Frame(panel, bg="#e7edf5", height=1).pack(fill="x", pady=(0, 24))

        self.tk.Label(
            panel, text="Welcome back", bg="white", fg="#1e293b",
            font=("Segoe UI", 17, "bold"), anchor="w"
        ).pack(fill="x")
        self.tk.Label(
            panel, text="Sign in with your authorized employee credentials.",
            bg="white", fg=MUTED, font=("Segoe UI", 10), anchor="w"
        ).pack(fill="x", pady=(3, 22))

        # Employee ID field
        self.tk.Label(
            panel, text="EMPLOYEE ID", bg="white", fg="#344967",
            font=("Segoe UI", 11, "bold"), anchor="w"
        ).pack(fill="x")
        self.login_id = self.tk.StringVar()
        id_entry = self.ttk.Entry(
            panel, textvariable=self.login_id, style="Login.TEntry"
        )
        id_entry.pack(fill="x", pady=(7, 0), ipady=9)
        self.login_id_error = self.tk.Label(
            panel, text="", bg="white", fg="#c62828",
            font=("Segoe UI", 10), wraplength=560, justify="left", anchor="w"
        )
        self.login_id_error.pack(fill="x", pady=(4, 13))

        # Password field and show/hide control
        self.tk.Label(
            panel, text="PASSWORD", bg="white", fg="#344967",
            font=("Segoe UI", 11, "bold"), anchor="w"
        ).pack(fill="x")
        self.login_password = self.tk.StringVar()
        password_row = self.tk.Frame(panel, bg="white")
        password_row.pack(fill="x", pady=(7, 0))
        pass_entry = self.ttk.Entry(
            password_row, textvariable=self.login_password,
            show="•", style="Login.TEntry"
        )
        pass_entry.pack(side="left", fill="x", expand=True, ipady=9)
        self.password_visible = False

        def toggle_password_visibility():
            self.password_visible = not self.password_visible
            pass_entry.configure(show="" if self.password_visible else "•")
            password_toggle.configure(
                text="Hide" if self.password_visible else "Show"
            )
            pass_entry.focus_set()

        password_toggle = self.tk.Button(
            password_row, text="Show", command=toggle_password_visibility,
            bg="#eaf1fb", fg=NAVY, activebackground="#dbe8f8",
            activeforeground=NAVY, relief="flat", bd=0,
            font=("Segoe UI", 10, "bold"), cursor="hand2",
            padx=20, pady=12
        )
        password_toggle.pack(side="left", padx=(10, 0))
        self.login_password_error = self.tk.Label(
            panel, text="", bg="white", fg="#c62828",
            font=("Segoe UI", 10), wraplength=560, justify="left", anchor="w"
        )
        self.login_password_error.pack(fill="x", pady=(4, 18))

        login_button = self.tk.Button(
            panel, text="LOGIN TO DASHBOARD", command=self._authenticate,
            bg=ACCENT, fg="white", activebackground="#1d4ed8",
            activeforeground="white", relief="flat", bd=0,
            font=("Segoe UI", 11, "bold"), cursor="hand2",
            pady=13
        )
        login_button.pack(fill="x", pady=(0, 16))

        self.tk.Label(
            panel, text="🔒  Authorized employees only",
            bg="white", fg="#8793a5", font=("Segoe UI", 9)
        ).pack(pady=(0, 2))

        # Consistent entry styling and keyboard navigation.
        try:
            self.ttk.Style(self.root).configure(
                "Login.TEntry", padding=(12, 9), font=("Segoe UI", 11)
            )
        except self.tk.TclError:
            pass

        self.login_id.trace_add(
            "write", lambda *_: self.login_id_error.configure(text="")
        )
        self.login_password.trace_add(
            "write", lambda *_: self.login_password_error.configure(text="")
        )
        pass_entry.bind("<Return>", lambda _event: self._authenticate())
        id_entry.bind("<Return>", lambda _event: pass_entry.focus_set())
        self.root.bind("<Return>", lambda _event: self._authenticate(), add="+")
        id_entry.focus_set()

    def _authenticate(self):
        emp_id = self.login_id.get().strip().upper()
        password = self.login_password.get()
        employee = EMPLOYEES.get(emp_id)

        # Keep the user on the login screen and provide a clear message.
        if not emp_id or not password:
            self.login_id_error.configure(
                text="Employee ID is required." if not emp_id else ""
            )
            self.login_password_error.configure(
                text="Password is required." if not password else ""
            )
            return

        # Show the error beside the field that needs correction.
        if employee is None or not employee.get("active", True):
            self.login_id_error.configure(
                text="Employee ID not found or suspended. Contact the branch manager."
            )
            self.login_password_error.configure(text="")
            self.login_password.set("")
            return

        supplied_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if not secrets.compare_digest(supplied_hash, employee["password_hash"]):
            self.login_id_error.configure(text="")
            self.login_password_error.configure(
                text="Incorrect password. Please try again."
            )
            self.login_password.set("")
            return

        self.login_id_error.configure(text="")
        self.login_password_error.configure(text="")
        self.employee_id, self.employee = emp_id, employee
        for child in self.root.winfo_children():
            child.destroy()
        self._build()
        self.refresh()

    def _has_permission(self, permission):
        return bool(self.employee and permission in self.employee["permissions"])

    def _require_permission(self, permission):
        if not self._has_permission(permission):
            self.messagebox.showwarning("Access restricted", "Your employee role is not authorized to perform this operation.")
            return False
        return True

    def logout(self):
        self.employee_id = None
        self.employee = None
        self.selected_number = None
        self._show_login()

    def _style(self):
        style = self.ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except self.tk.TclError:
            pass
        compact = self.compact_ui
        style.configure(
            "Treeview",
            rowheight=29 if compact else 36,
            font=("Segoe UI", 10 if compact else 12),
            background="white",
            fieldbackground="white",
        )
        style.configure(
            "Treeview.Heading",
            font=("Segoe UI", 10 if compact else 12, "bold"),
            background="#e8eef7",
        )
        style.configure("TButton", font=("Segoe UI", 9 if compact else 11), padding=(6, 4) if compact else (10, 8))
        style.configure("TEntry", font=("Segoe UI", 10 if compact else 12), padding=4 if compact else 7)
        style.configure(
            "Invalid.TEntry",
            font=("Segoe UI", 10 if compact else 12),
            padding=4 if compact else 7,
            fieldbackground="#fff1f1",
        )
        style.configure("TCombobox", font=("Segoe UI", 10 if compact else 12), padding=4 if compact else 6)

    def _build(self):
        tk, ttk = self.tk, self.ttk
        compact = self.compact_ui
        self.app_frame = tk.Frame(self.root, bg="#f3f6fb")
        self.app_frame.pack(fill="both", expand=True)
        parent = self.app_frame
        header_h = 76 if compact else 100
        outer_x = 12 if compact else 24
        outer_y = 10 if compact else 20

        # Header
        header = tk.Frame(parent, bg="#12233f", height=header_h)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="◆  BANK MANAGEMENT SYSTEM",
            bg="#12233f",
            fg="white",
            font=("Segoe UI", 18 if compact else 24, "bold"),
        ).pack(side="left", padx=14 if compact else 28)

        self.header_subtitle = tk.Label(
            header,
            text="BANK MANAGEMENT  /  CUSTOMER OPERATIONS",
            bg="#12233f",
            fg="#b9c9e3",
            font=("Segoe UI", 9 if compact else 12, "bold"),
        )
        self.header_subtitle.pack(side="right", padx=14 if compact else 28)
        tk.Label(header, text=f"{self.employee['name']}  |  {self.employee['role']}", bg="#12233f", fg="#ffffff", font=("Segoe UI", 9 if compact else 10, "bold")).pack(side="right", padx=10)
        ttk.Button(header, text="Logout", command=self.logout).pack(side="right", padx=8)

        # Main dashboard body inside a vertical scroll area. This keeps every
        # manager operation (including employee management) reachable on
        # smaller laptop screens without hiding controls below the fold.
        scroll_host = tk.Frame(parent, bg="#f3f6fb")
        scroll_host.pack(fill="both", expand=True)
        dashboard_canvas = tk.Canvas(
            scroll_host, bg="#f3f6fb", highlightthickness=0, bd=0
        )
        dashboard_scrollbar = ttk.Scrollbar(
            scroll_host, orient="vertical", command=dashboard_canvas.yview
        )
        dashboard_canvas.configure(yscrollcommand=dashboard_scrollbar.set)
        dashboard_scrollbar.pack(side="right", fill="y")
        dashboard_canvas.pack(side="left", fill="both", expand=True)

        body = tk.Frame(dashboard_canvas, bg="#f3f6fb")
        body_window = dashboard_canvas.create_window(
            (outer_x, outer_y), window=body, anchor="nw"
        )

        def update_dashboard_scrollregion(_event=None):
            # Keep the embedded body as wide as the viewport, then measure the
            # complete body (including tall side panels) for vertical scrolling.
            dashboard_canvas.itemconfigure(
                body_window, width=max(300, dashboard_canvas.winfo_width() - outer_x * 2)
            )
            dashboard_canvas.configure(scrollregion=dashboard_canvas.bbox("all"))

        body.bind("<Configure>", update_dashboard_scrollregion)
        dashboard_canvas.bind("<Configure>", update_dashboard_scrollregion)

        def dashboard_mousewheel(event):
            if getattr(event, "delta", 0):
                dashboard_canvas.yview_scroll(int(-event.delta / 120), "units")
            elif getattr(event, "num", None) == 4:
                dashboard_canvas.yview_scroll(-3, "units")
            elif getattr(event, "num", None) == 5:
                dashboard_canvas.yview_scroll(3, "units")

        def bind_dashboard_wheel(widget):
            widget.bind("<MouseWheel>", dashboard_mousewheel, add="+")
            widget.bind("<Button-4>", dashboard_mousewheel, add="+")
            widget.bind("<Button-5>", dashboard_mousewheel, add="+")
            for child in widget.winfo_children():
                bind_dashboard_wheel(child)

        bind_dashboard_wheel(body)
        body.bind("<Enter>", lambda _e: bind_dashboard_wheel(body), add="+")

        # Summary cards
        cards = tk.Frame(body, bg="#f3f6fb")
        cards.pack(fill="x", pady=(0, 10 if compact else 20))
        self.card_values = {}

        for title, key in [
            ("ACTIVE ACCOUNTS", "accounts"),
            ("TOTAL DEPOSITS", "deposits"),
            ("TRANSACTIONS", "transactions"),
        ]:
            card = tk.Frame(
                cards,
                bg="white",
                highlightbackground="#d8e1ee",
                highlightthickness=1,
                padx=12 if compact else 22,
                pady=9 if compact else 16,
            )
            card.pack(side="left", fill="both", expand=True, padx=(0, 14))

            tk.Label(
                card,
                text=title,
                bg="white",
                fg="#66758b",
                font=("Segoe UI", 9 if compact else 11, "bold"),
            ).pack(anchor="w")

            value = tk.Label(
                card,
                text="—",
                bg="white",
                fg="#142642",
                font=("Segoe UI", 20 if compact else 27, "bold"),
            )
            value.pack(anchor="w", pady=(4 if compact else 7, 0))
            self.card_values[key] = value

        # Account title, search and refresh
        toolbar = tk.Frame(body, bg="#f3f6fb")
        toolbar.pack(fill="x", pady=(0, 8 if compact else 14))

        tk.Label(
            toolbar,
            text="Customer Accounts",
            bg="#f3f6fb",
            fg="#142642",
            font=("Segoe UI", 16 if compact else 20, "bold"),
        ).pack(side="left")

        self.search_var = tk.StringVar()
        search = ttk.Entry(toolbar, textvariable=self.search_var, width=22 if compact else 30)
        search.pack(side="right", padx=(10, 0))
        search.bind("<KeyRelease>", lambda _event: self.refresh())

        ttk.Button(toolbar, text="Refresh", command=self.refresh).pack(
            side="right", padx=(10, 0)
        )
        ttk.Button(
            toolbar, text="Closed Accounts", command=self.show_closed_accounts
        ).pack(side="right", padx=(10, 0))
        ttk.Button(
            toolbar, text="Active Accounts", command=self.show_active_accounts
        ).pack(side="right", padx=(10, 0))

        tk.Label(
            toolbar,
            text="Search name / account / phone / email",
            bg="#f3f6fb",
            fg="#66758b",
            font=("Segoe UI", 9 if compact else 10),
        ).pack(side="right", padx=5 if compact else 10)

        # Main content: operations panel and account table
        main = tk.Frame(body, bg="#f3f6fb")
        main.pack(fill="both", expand=True)

        side = tk.Frame(main, bg="#e7edf6", width=180 if compact else 220, padx=8 if compact else 14, pady=8 if compact else 16)
        side.pack(side="left", fill="y", padx=(0, 8 if compact else 16))
        # Let the Operations panel request the full height of all its buttons.
        # Disabling pack propagation here fixed the panel to the height of the
        # neighboring table, which clipped the lower operations on shorter screens.
        side.pack_propagate(True)

        tk.Label(
            side,
            text="OPERATIONS",
            bg="#e7edf6",
            fg="#52637b",
            font=("Segoe UI", 10 if compact else 12, "bold"),
        ).pack(anchor="w", padx=5, pady=(2, 6 if compact else 14))

        actions = [
            ("＋  Create Account", self.create_account, "create"),
            ("✎  Update Details", self.update_account, "update"),
            ("↓  Deposit", lambda: self.money_operation("deposit"), "deposit"),
            ("↑  Withdraw", lambda: self.money_operation("withdraw"), "withdraw"),
            ("⇄  Transfer Funds", self.transfer, "transfer"),
            ("▤  Statement", self.statement, "statement"),
            ("×  Close Account", self.close_account, "close"),
            ("◉  Account Details", self.details, "details"),
        ]
        for label, command, permission in actions:
            if self._has_permission(permission):
                ttk.Button(side, text=label, command=command).pack(fill="x", pady=2 if compact else 5)
        if self._has_permission("manage_employees"):
            ttk.Separator(side, orient="horizontal").pack(fill="x", pady=8)
            ttk.Button(side, text="＋  Add Employee", command=self.add_employee).pack(fill="x", pady=3)
            ttk.Button(side, text="⊘  Suspend Employee", command=self.suspend_employee).pack(fill="x", pady=3)
            ttk.Button(side, text="☷  Employee List", command=self.show_employees).pack(fill="x", pady=3)
            ttk.Button(side, text="↻  Reset Bank System", command=self.reset_bank_system).pack(fill="x", pady=3)
        if self._has_permission("view"):
            tk.Label(side, text="Manager access: view and audit", bg="#e7edf6", fg="#344967", wraplength=155 if compact else 185, justify="left", font=("Segoe UI", 9 if compact else 10), padx=5, pady=5).pack(side="bottom", anchor="w")

        tk.Label(
            side,
            text="Important:\nPhone numbers are required and must be unique.",
            bg="#e7edf6",
            fg="#344967",
            wraplength=155 if compact else 185,
            justify="left",
            font=("Segoe UI", 9 if compact else 11),
            padx=5,
            pady=5 if compact else 10,
        ).pack(side="bottom", anchor="w", padx=4, pady=8)

        # Accounts table
        table_frame = tk.Frame(
            main,
            bg="white",
            highlightbackground="#d8e1ee",
            highlightthickness=1,
        )
        table_frame.pack(side="left", fill="both", expand=True)

        cols = ("account", "name", "phone", "email", "balance", "status")
        self.tree = ttk.Treeview(
            table_frame,
            columns=cols,
            show="headings",
            selectmode="browse",
        )

        headings = {
            "account": "ACCOUNT NUMBER",
            "name": "CUSTOMER",
            "phone": "PHONE",
            "email": "EMAIL",
            "balance": "BALANCE",
            "status": "STATUS",
        }
        widths = {
            "account": 120 if compact else 145,
            "name": 135 if compact else 170,
            "phone": 105 if compact else 135,
            "email": 170 if compact else 220,
            "balance": 110 if compact else 135,
            "status": 75 if compact else 90,
        }
        for col in cols:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], minwidth=60 if compact else 75, anchor="w", stretch=True)

        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(
            yscrollcommand=yscroll.set,
            xscrollcommand=xscroll.set,
        )

        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=(8, 0))
        yscroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=(8, 0))
        xscroll.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        table_frame.bind("<Configure>", self._resize_table_columns)
        self.root.bind("<Configure>", self._adapt_header)

        # Bottom status bar
        self.status = tk.StringVar(value="Ready")
        tk.Label(
            parent,
            textvariable=self.status,
            bg="#e8eef7",
            fg="#344967",
            anchor="w",
            padx=22,
            pady=6 if compact else 10,
            font=("Segoe UI", 10 if compact else 12),
        ).pack(fill="x")

    def _resize_table_columns(self, event=None):
        """Distribute table width across columns to avoid clipping on small screens."""
        if not hasattr(self, "tree"):
            return
        available = max(420, self.tree.winfo_width() - 24)
        weights = {"account": 1.15, "name": 1.25, "phone": 1.0, "email": 1.65, "balance": 1.05, "status": 0.7}
        total = sum(weights.values())
        compact = self.compact_ui
        minimums = {"account": 85, "name": 85, "phone": 70, "email": 100, "balance": 85, "status": 60}
        for col, weight in weights.items():
            width = max(minimums[col], int(available * weight / total))
            self.tree.column(col, width=width, stretch=True)

    def _adapt_header(self, event=None):
        """Avoid header label collisions when the user resizes the window."""
        if event is not None and event.widget is not self.root:
            return
        if not hasattr(self, "header_subtitle"):
            return
        if self.root.winfo_width() < 1050:
            self.header_subtitle.pack_forget()
        elif not self.header_subtitle.winfo_manager():
            self.header_subtitle.pack(side="right", padx=14 if self.compact_ui else 28)

    def _selected(self, active=True):
        from tkinter import messagebox
        if self.selected_number and self.selected_number in self.bank.accounts:
            acc = self.bank.accounts[self.selected_number]
            if not active or acc.get("active"): return acc
        messagebox.showwarning("Select an account", "Please select an account from the customer table first.")
        return None

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if selection: self.selected_number = selection[0]

    def refresh(self):
        """Keep the dashboard empty until a search is entered; show matches directly."""
        from decimal import Decimal
        query = self.search_var.get().strip().casefold() if hasattr(self, "search_var") else ""
        if hasattr(self, "tree"):
            for item in self.tree.get_children():
                self.tree.delete(item)
            accounts = sorted(self.bank.accounts.values(), key=lambda a: a["name"].casefold())
            active = [a for a in accounts if a.get("active")]
            matches = []
            if query:
                for account in active:
                    searchable = " ".join(
                        str(account.get(k, ""))
                        for k in ("account_number", "name", "phone", "email")
                    ).casefold()
                    if query in searchable:
                        matches.append(account)
                        self.tree.insert(
                            "", "end", iid=account["account_number"],
                            values=(account["account_number"], account["name"],
                                    account.get("phone", ""), account.get("email", ""),
                                    money_text(Decimal(account["balance"])), "Active")
                        )
            if self.selected_number not in {a["account_number"] for a in active}:
                self.selected_number = None
            self.card_values["accounts"].configure(text=str(len(active)))
            total = sum((Decimal(a["balance"]) for a in active), Decimal("0.00"))
            self.card_values["deposits"].configure(text=money_text(total))
            self.card_values["transactions"].configure(text=str(len(self.bank.transactions)))
            if query:
                self.status.set(f"Search results: {len(matches)} matching active account(s)  •  Database: {self.bank.data_file.resolve()}")
            else:
                self.status.set(f"Enter a search to display customer accounts  •  {len(active)} active account(s) available in Active Accounts")

    def show_active_accounts(self):
        """Display all active customer accounts for every signed-in employee."""
        from decimal import Decimal
        active = sorted(
            (a for a in self.bank.accounts.values() if a.get("active")),
            key=lambda a: a.get("name", "").casefold(),
        )
        win = self.tk.Toplevel(self.root)
        win.title("Active Accounts")
        win.geometry("900x480")
        win.minsize(680, 340)
        win.configure(bg="#f3f6fb")
        header = self.tk.Frame(win, bg="#12233f", padx=18, pady=14)
        header.pack(fill="x")
        self.tk.Label(header, text="ACTIVE CUSTOMER ACCOUNTS", bg="#12233f", fg="white",
                      font=("Segoe UI", 16, "bold")).pack(anchor="w")
        self.tk.Label(header, text=f"{len(active)} active account(s)", bg="#12233f", fg="#c5d2e5",
                      font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))
        frame = self.tk.Frame(win, bg="white", padx=10, pady=10)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        columns = ("account", "name", "phone", "email", "balance")
        tree = self.ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        headings = {"account": "ACCOUNT NUMBER", "name": "CUSTOMER", "phone": "PHONE",
                    "email": "EMAIL", "balance": "BALANCE"}
        widths = {"account": 140, "name": 160, "phone": 115, "email": 210, "balance": 120}
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=widths[col], minwidth=75, anchor="w")
        yscroll = self.ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=yscroll.set)
        tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        for account in active:
            tree.insert("", "end", iid=account["account_number"], values=(
                account["account_number"], account.get("name", ""), account.get("phone", ""),
                account.get("email", ""), money_text(Decimal(account["balance"]))
            ))
        def select_account(_event=None):
            selected = tree.selection()
            if selected:
                self.selected_number = selected[0]
                self.search_var.set(selected[0])
                self.refresh()
                win.destroy()
        tree.bind("<Double-1>", select_account)
        if not active:
            self.tk.Label(frame, text="No active accounts are currently available.", bg="white",
                          fg="#66758b", font=("Segoe UI", 11)).place(relx=0.5, rely=0.5, anchor="center")

    def _dialog(self, title, fields, initial=None, validators=None):
        """
        Reusable form with live, field-level validation.
        Invalid messages appear beneath the relevant input. The form remains
        open and preserves values until all validators accept the submission.
        """
        validators = validators or {}
        win = self.tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg="white")
        win.transient(self.root)
        win.grab_set()
        win.resizable(False, False)

        frame = self.tk.Frame(win, bg="white", padx=22, pady=20)
        frame.pack(fill="both", expand=True)
        self.tk.Label(
            frame, text=title, bg="white", fg="#142642",
            font=("Segoe UI", 15, "bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))

        variables, entry_widgets, error_labels = {}, {}, {}
        touched = set()
        result = {"value": None}

        def validate_field(key, value):
            validator = validators.get(key)
            if validator is None:
                return ""
            try:
                validator(value)
                return ""
            except (ValueError, InvalidOperation) as exc:
                return str(exc) or "Please enter a valid value."

        def show_error(key, message):
            error_labels[key].configure(text=message)
            entry_widgets[key].configure(style="Invalid.TEntry" if message else "TEntry")

        for index, (key, label) in enumerate(fields):
            input_row = 1 + index * 2
            error_row = input_row + 1

            self.tk.Label(
                frame, text=label, bg="white", fg="#52637b",
                font=("Segoe UI", 10)
            ).grid(row=input_row, column=0, sticky="w", padx=(0, 15), pady=(8, 2))

            var = self.tk.StringVar(value=(initial or {}).get(key, ""))
            entry = self.ttk.Entry(frame, textvariable=var, width=34)
            entry.grid(row=input_row, column=1, pady=(6, 0), sticky="ew")
            variables[key] = var
            entry_widgets[key] = entry

            error = self.tk.Label(
                frame, text="", bg="white", fg="#c62828",
                font=("Segoe UI", 8), wraplength=300, justify="left"
            )
            error.grid(row=error_row, column=1, sticky="w", pady=(1, 3))
            error_labels[key] = error

            def on_change(*_args, field=key, field_var=var):
                touched.add(field)
                # Recheck already-touched fields too, so dependent checks such
                # as transfer amount vs. destination balance stay current.
                for touched_key, _field_label in fields:
                    if touched_key in touched:
                        show_error(
                            touched_key,
                            validate_field(touched_key, variables[touched_key].get())
                        )

            var.trace_add("write", on_change)
            entry.bind(
                "<FocusOut>",
                lambda _event, field=key, field_var=var:
                    show_error(field, validate_field(field, field_var.get()))
            )

        def submit():
            cleaned = {key: var.get().strip() for key, var in variables.items()}
            errors = {}
            # Validate in field order so dependent validators (e.g. transfer
            # destination followed by amount) receive the latest values.
            for key, _label in fields:
                if key in validators:
                    message = validate_field(key, cleaned[key])
                    if message:
                        errors[key] = message
                    show_error(key, message)

            if errors:
                first_invalid = next(key for key, _label in fields if key in errors)
                entry_widgets[first_invalid].focus_set()
                return

            result["value"] = cleaned
            win.destroy()

        buttons = self.tk.Frame(frame, bg="white")
        buttons.grid(
            row=1 + len(fields) * 2, column=0, columnspan=2,
            sticky="e", pady=(16, 0)
        )
        self.ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="right", padx=(8, 0))
        self.ttk.Button(buttons, text="Save / Continue", command=submit).pack(side="right")
        win.bind("<Return>", lambda _event: submit())
        win.bind("<Escape>", lambda _event: win.destroy())
        win.update_idletasks()
        win.geometry(f"+{self.root.winfo_rootx()+100}+{self.root.winfo_rooty()+80}")
        if fields:
            entry_widgets[fields[0][0]].focus_set()
        self.root.wait_window(win)
        return result["value"]

    def _phone_unique(self, phone, exclude=None):
        normalized = validate_phone(phone)
        for number, account in self.bank.accounts.items():
            if number != exclude and account.get("phone") == normalized:
                raise ValueError("This phone number is already registered to another account.")
        return normalized

    def _persist(self, rollback):
        if not self.bank.storage_safe: raise RuntimeError("Storage is in recovery mode; changes are disabled.")
        if not self.bank._commit():
            rollback(); raise RuntimeError("Could not save the change. The operation was rolled back.")
        self.refresh()

    def _employee_id_next(self):
        numbers = [int(x[3:]) for x in EMPLOYEES if x.startswith("EMP") and x[3:].isdigit()]
        return f"EMP{max(numbers or [0]) + 1:03d}"

    def reset_bank_system(self):
        """Manager-only destructive reset: clear all bank data and restore default employees."""
        if not self._require_permission("manage_employees"):
            return
        if not self.messagebox.askyesno("Reset Bank System",
                "This will permanently delete ALL customer accounts and transaction history, and remove additional employees.\n\nThe four default employee accounts will be restored. Continue?",
                icon="warning"):
            return
        if not self.messagebox.askyesno("Confirm permanent reset",
                "Are you absolutely sure? This action cannot be undone unless you have a database backup."):
            return
        try:
            with get_connection() as conn:
                conn.execute("DELETE FROM accounts")
                conn.execute("DELETE FROM transactions")
                conn.execute("DELETE FROM employees")
                for emp_id, rec in DEFAULT_EMPLOYEES.items():
                    conn.execute("INSERT INTO employees VALUES (?,?,?,?,?,?)",
                        (emp_id, rec["name"], rec["role"], json.dumps(sorted(rec["permissions"])), rec["password_hash"], 1))
            load_employee_records()
            self.bank.accounts.clear()
            self.bank.transactions.clear()
            self.selected_number = None
            self.refresh()
            self.messagebox.showinfo("Reset complete", "The bank database is now fresh. Four default employee accounts have been restored.")
            self.logout()
        except sqlite3.Error as exc:
            self.messagebox.showerror("Reset failed", f"The database could not be reset: {exc}")

    def add_employee(self):
        if not self._require_permission("manage_employees"):
            return
        roles = ", ".join(ROLE_PERMISSIONS)
        data = self._dialog(
            "Add employee",
            [("name", "Employee full name"), ("role", f"Role ({roles})"), ("password", "Temporary password (min 6 characters)")],
            validators={
                "name": validate_name,
                "role": lambda v: v.strip() if v.strip() in ROLE_PERMISSIONS else (_ for _ in ()).throw(ValueError(f"Choose one of: {roles}.")),
                "password": lambda v: v if len(v) >= 6 else (_ for _ in ()).throw(ValueError("Password must contain at least 6 characters.")),
            },
        )
        if not data:
            return
        emp_id = self._employee_id_next()
        EMPLOYEES[emp_id] = {
            "name": validate_name(data["name"]),
            "role": data["role"].strip(),
            "permissions": set(ROLE_PERMISSIONS[data["role"].strip()]),
            "password_hash": hashlib.sha256(data["password"].encode("utf-8")).hexdigest(),
            "active": True,
        }
        try:
            save_employee_records()
            self.messagebox.showinfo("Employee added", f"Employee created successfully.\nEmployee ID: {emp_id}\nRole: {data['role']}\nPlease share the ID and temporary password securely.")
        except OSError as exc:
            EMPLOYEES.pop(emp_id, None)
            self.messagebox.showerror("Save failed", f"Could not save employee: {exc}")

    def suspend_employee(self):
        if not self._require_permission("manage_employees"):
            return
        data = self._dialog("Suspend employee", [("employee_id", "Employee ID")], validators={
            "employee_id": lambda v: v.strip().upper() if v.strip().upper() in EMPLOYEES and EMPLOYEES[v.strip().upper()].get("active", True) else (_ for _ in ()).throw(ValueError("Enter an existing active employee ID."))
        })
        if not data:
            return
        emp_id = data["employee_id"].strip().upper()
        if emp_id == self.employee_id or EMPLOYEES[emp_id].get("role") == "Branch Manager":
            self.messagebox.showwarning("Cannot suspend", "The logged-in manager or another Branch Manager cannot be suspended here.")
            return
        if not self.messagebox.askyesno("Confirm suspension", f"Suspend {EMPLOYEES[emp_id]['name']} ({emp_id})? They will no longer be able to log in."):
            return
        EMPLOYEES[emp_id]["active"] = False
        try:
            save_employee_records()
            self.messagebox.showinfo("Employee suspended", f"{emp_id} has been suspended.")
        except OSError as exc:
            EMPLOYEES[emp_id]["active"] = True
            self.messagebox.showerror("Save failed", f"Could not save suspension: {exc}")

    def show_employees(self):
        if not self._require_permission("manage_employees"):
            return
        win = self.tk.Toplevel(self.root)
        win.title("Employee Directory")
        win.geometry("760x430")
        win.configure(bg="white")
        self.tk.Label(win, text="EMPLOYEE DIRECTORY", bg="#12233f", fg="white", padx=16, pady=14,
                      font=("Segoe UI", 15, "bold")).pack(fill="x")
        cols = ("id", "name", "role", "status")
        tree = self.ttk.Treeview(win, columns=cols, show="headings")
        for col, title, width in [("id", "EMPLOYEE ID", 120), ("name", "NAME", 220), ("role", "ROLE", 220), ("status", "STATUS", 120)]:
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True, padx=14, pady=14)
        for emp_id, employee in sorted(EMPLOYEES.items()):
            tree.insert("", "end", values=(emp_id, employee.get("name", ""), employee.get("role", ""), "Active" if employee.get("active", True) else "Suspended"))

    def create_account(self):
        if not self._require_permission("create"): return
        from tkinter import messagebox
        def validate_opening(raw):
            opening = parse_money(raw)
            if opening < MIN_OPENING_BALANCE:
                raise ValueError(f"Opening deposit must be at least {money_text(MIN_OPENING_BALANCE)}.")
            if opening > MAX_BALANCE:
                raise ValueError(f"Maximum account balance is {money_text(MAX_BALANCE)}.")
            return opening

        data = self._dialog(
            "Create customer account",
            [
                ("name", "Full name"),
                ("phone", "Mobile number (10 digits or +91)"),
                ("email", "Email address"),
                ("balance", "Opening deposit (minimum ₹500)"),
            ],
            validators={
                "name": validate_name,
                "phone": self._phone_unique,
                "email": validate_email,
                "balance": validate_opening,
            },
        )
        if not data:
            return
        try:
            name = validate_name(data["name"])
            phone = self._phone_unique(data["phone"])
            email = validate_email(data["email"])
            opening = validate_opening(data["balance"])
            number=self.bank._new_account_number(set(self.bank.accounts)); acc={"account_number":number,"name":name,"phone":phone,"email":email,"balance":str(opening),"created_at":now_text(),"active":True}
            self.bank.accounts[number]=acc; self.bank._record("ACCOUNT_CREATED", number, opening, opening, "Opening deposit")
            try: self._persist(lambda: (self.bank.accounts.pop(number,None), self.bank.transactions.pop()))
            except Exception: raise
            self.selected_number=number; self.messagebox.showinfo("Account created", f"Account created successfully.\n\nAccount number: {number}\nCustomer: {name}\nOpening balance: {money_text(opening)}\nPlease save the account number.")
        except (ValueError, RuntimeError) as exc: self.messagebox.showerror("Unable to create account", str(exc))

    def update_account(self):
        if not self._require_permission("update"):
            return

        # Ask for the account number first instead of depending on a selected
        # row in the dashboard. The edit form opens only for a valid active account.
        def validate_existing_account(raw):
            number = validate_account_number(raw)
            account = self.bank.accounts.get(number)
            if account is None or not account.get("active"):
                raise ValueError("No active account was found for this account number.")
            return number

        lookup = self._dialog(
            "Find account to update",
            [("account_number", "Enter 11-digit account number")],
            validators={"account_number": validate_existing_account},
        )
        if not lookup:
            return

        account_number = validate_existing_account(lookup["account_number"])
        acc = self.bank.accounts[account_number]

        validators = {
            "name": validate_name,
            "phone": lambda value: self._phone_unique(value, acc["account_number"]),
            "email": validate_email,
        }
        data = self._dialog(
            "Update customer details",
            [("name", "Full name"), ("phone", "Mobile number"), ("email", "Email address")],
            {"name": acc["name"], "phone": acc["phone"], "email": acc["email"]},
            validators=validators,
        )
        if not data:
            return
        try:
            name = validate_name(data["name"])
            phone = self._phone_unique(data["phone"], acc["account_number"])
            email = validate_email(data["email"])
            old = (acc["name"], acc["phone"], acc["email"])
            if old == (name, phone, email):
                self.messagebox.showinfo("No changes", "No customer details were changed.")
                return
            acc.update(name=name, phone=phone, email=email)
            self.bank._record("ACCOUNT_UPDATED", acc["account_number"], details="Customer details updated")
            self._persist(lambda: (
                acc.update(name=old[0], phone=old[1], email=old[2]),
                self.bank.transactions.pop()
            ))
            self.messagebox.showinfo("Updated", "Customer details updated successfully.")
        except (ValueError, RuntimeError) as exc:
            self.messagebox.showerror("Update failed", str(exc))

    def money_operation(self, operation):
        if operation not in {"deposit", "withdraw"}:
            return
        if not self._require_permission(operation):
            return

        account_holder = {"account": None}

        def validate_target(raw):
            account_holder["account"] = None
            number = validate_account_number(raw)
            account = self.bank._get_account(number)
            if account is None:
                raise ValueError("No active account found. Check the account number.")
            account_holder["account"] = account
            return number

        def validate_amount(raw):
            account = account_holder.get("account")
            if account is None:
                raise ValueError("Enter a valid active account number first.")
            amount = parse_money(raw)
            current_balance = Decimal(account["balance"])
            if operation == "deposit":
                if current_balance + amount > MAX_BALANCE:
                    raise ValueError(f"Maximum account balance is {money_text(MAX_BALANCE)}.")
            elif amount > current_balance:
                raise ValueError(
                    f"Insufficient funds. Available balance: {money_text(current_balance)}."
                )
            return amount

        data = self._dialog(
            "Deposit money" if operation == "deposit" else "Withdraw money",
            [("account_number", "Customer account number (11 digits)"), ("amount", "Amount (₹)")],
            validators={"account_number": validate_target, "amount": validate_amount},
        )
        if not data:
            return
        try:
            number = validate_account_number(data["account_number"])
            acc = self.bank._get_account(number)
            if acc is None:
                raise ValueError("No active account found. Check the account number.")
            amount = parse_money(data["amount"])
            old = Decimal(acc["balance"])
            if operation == "withdraw" and amount > old:
                raise ValueError(f"Insufficient funds. Available balance: {money_text(old)}.")
            new = old + amount if operation == "deposit" else old - amount
            if operation == "deposit" and new > MAX_BALANCE:
                raise ValueError(f"Maximum account balance is {money_text(MAX_BALANCE)}.")
            if not self.messagebox.askyesno(
                "Confirm transaction",
                f"Confirm {operation} of {money_text(amount)} for "
                f"{acc['name']} ({acc['account_number']})?"
            ):
                return
            acc["balance"] = str(new)
            self.bank._record(
                "DEPOSIT" if operation == "deposit" else "WITHDRAWAL",
                acc["account_number"], amount, new
            )
            self._persist(lambda: (acc.update(balance=str(old)), self.bank.transactions.pop()))
            self.messagebox.showinfo(
                "Success", f"{operation.title()} successful for {acc['name']}.\nNew balance: {money_text(new)}"
            )
        except (ValueError, RuntimeError) as exc:
            self.messagebox.showerror("Transaction failed", str(exc))

    def show_closed_accounts(self):
        """Display archived/closed customer accounts for every signed-in employee."""
        closed = sorted(
            (a for a in self.bank.accounts.values() if not a.get("active")),
            key=lambda a: a.get("name", "").casefold(),
        )
        win = self.tk.Toplevel(self.root)
        win.title("Closed Accounts")
        win.geometry("900x480")
        win.minsize(680, 340)
        win.configure(bg="#f3f6fb")
        header = self.tk.Frame(win, bg="#12233f", padx=18, pady=14)
        header.pack(fill="x")
        self.tk.Label(
            header, text="CLOSED ACCOUNTS ARCHIVE", bg="#12233f", fg="white",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        self.tk.Label(
            header, text=f"{len(closed)} closed account(s) retained for audit and reference",
            bg="#12233f", fg="#c5d2e5", font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(4, 0))
        frame = self.tk.Frame(win, bg="white", padx=10, pady=10)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        columns = ("account", "name", "phone", "email", "balance", "closed_on")
        tree = self.ttk.Treeview(frame, columns=columns, show="headings")
        headings = {
            "account": "ACCOUNT NUMBER", "name": "CUSTOMER", "phone": "PHONE",
            "email": "EMAIL", "balance": "FINAL BALANCE", "closed_on": "CLOSED ON"
        }
        widths = {"account": 130, "name": 145, "phone": 105, "email": 175, "balance": 115, "closed_on": 150}
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=widths[col], minwidth=75, anchor="w")
        yscroll = self.ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=yscroll.set)
        tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        for account in closed:
            number = account["account_number"]
            closure = next(
                (tx.get("timestamp", "") for tx in reversed(self.bank.transactions)
                 if tx.get("account_number") == number and tx.get("action") == "ACCOUNT_CLOSED"),
                "—",
            )
            tree.insert("", "end", iid=number, values=(
                number, account.get("name", ""), account.get("phone", ""),
                account.get("email", ""), money_text(Decimal(account["balance"])), closure
            ))
        if not closed:
            self.tk.Label(
                frame, text="No closed accounts are currently available.",
                bg="white", fg="#66758b", font=("Segoe UI", 11)
            ).place(relx=0.5, rely=0.5, anchor="center")

    def transfer(self):
        if not self._require_permission("transfer"):
            return
        source = self._selected()
        if not source:
            return

        source_balance = Decimal(source["balance"])
        target_holder = {"account": None}

        def validate_target(raw):
            target_holder["account"] = None
            target_num = validate_account_number(raw)
            if target_num == source["account_number"]:
                raise ValueError("Source and destination accounts must be different.")
            target = self.bank._get_account(target_num)
            if not target:
                raise ValueError("Destination active account was not found.")
            target_holder["account"] = target
            return target_num

        def validate_transfer_amount(raw):
            amount = parse_money(raw)
            if amount > source_balance:
                raise ValueError(
                    f"Insufficient funds. Available balance: {money_text(source_balance)}."
                )
            target = target_holder.get("account")
            if target and Decimal(target["balance"]) + amount > MAX_BALANCE:
                raise ValueError("Destination balance would exceed the allowed maximum.")
            return amount

        data = self._dialog(
            "Transfer funds",
            [("target", "Destination account number"), ("amount", "Amount (₹)")],
            validators={
                "target": validate_target,
                "amount": validate_transfer_amount,
            },
        )
        if not data:
            return
        try:
            target_num = validate_target(data["target"])
            target = self.bank._get_account(target_num)
            if not target:
                raise ValueError("Destination active account was not found.")
            amount = validate_transfer_amount(data["amount"])
            old_s = Decimal(source["balance"])
            old_t = Decimal(target["balance"])
            if not self.messagebox.askyesno(
                "Confirm transfer",
                f"Transfer {money_text(amount)}\\n"
                f"From: {source['name']} ({source['account_number']})\\n"
                f"To: {target['name']} ({target_num})?"
            ):
                return

            source["balance"] = str(old_s - amount)
            target["balance"] = str(old_t + amount)
            ref = uuid.uuid4().hex.upper()
            self.bank._record(
                "TRANSFER_OUT", source["account_number"], amount, old_s - amount,
                f"Transfer to {target_num}; transfer_id={ref}"
            )
            self.bank._record(
                "TRANSFER_IN", target_num, amount, old_t + amount,
                f"Transfer from {source['account_number']}; transfer_id={ref}"
            )
            self._persist(lambda: (
                source.update(balance=str(old_s)),
                target.update(balance=str(old_t)),
                setattr(self.bank, "transactions", self.bank.transactions[:-2])
            ))
            self.messagebox.showinfo("Transfer complete", f"Transfer successful.\\nReference: {ref}")
        except (ValueError, RuntimeError) as exc:
            self.messagebox.showerror("Transfer failed", str(exc))

    def details(self):
        if not self._require_permission("details"): return
        from tkinter import messagebox
        acc=self._selected(active=False)
        if acc:messagebox.showinfo("Account details",f"Account number: {acc['account_number']}\nName: {acc['name']}\nPhone: {acc.get('phone','')}\nEmail: {acc.get('email','')}\nBalance: {money_text(Decimal(acc['balance']))}\nCreated: {acc.get('created_at','')}\nStatus: {'Active' if acc['active'] else 'Closed'}")

    def statement(self):
        if not self._require_permission("statement"): return
        from tkinter import messagebox
        acc=self._selected(active=False)
        if not acc:return
        rows=[tx for tx in self.bank.transactions if tx.get("account_number")==acc["account_number"]]
        win=self.tk.Toplevel(self.root); win.title("Transaction statement"); win.geometry("850x430"); win.configure(bg="white")
        self.tk.Label(win,text=f"Statement — {acc['name']}  |  {acc['account_number']}",bg="white",fg="#142642",font=("Segoe UI",14,"bold")).pack(anchor="w",padx=16,pady=12)
        cols=("date","action","amount","balance","details"); tree=self.ttk.Treeview(win,columns=cols,show="headings")
        for col,title,width in [("date","DATE / TIME",175),("action","TYPE",135),("amount","AMOUNT",110),("balance","BALANCE AFTER",130),("details","DETAILS / REFERENCE",270)]:tree.heading(col,text=title);tree.column(col,width=width,anchor="w")
        tree.pack(fill="both",expand=True,padx=12,pady=(0,12))
        for tx in sorted(rows,key=lambda x:x.get("timestamp","")):
            amt=money_text(Decimal(tx["amount"])) if tx.get("amount") else "—"; bal=money_text(Decimal(tx["balance_after"])) if tx.get("balance_after") else "—"
            tree.insert("","end",values=(tx.get("timestamp",""),tx.get("action",""),amt,bal,tx.get("details","") or tx.get("transaction_id","")))
        if not rows:messagebox.showinfo("No transactions", "No transaction history exists for this account.")

    def close_account(self):
        if not self._require_permission("close"):
            return
        from tkinter import messagebox

        account_holder = {"account": None}
        def validate_target(raw):
            number = validate_account_number(raw)
            account = self.bank._get_account(number)
            if account is None:
                raise ValueError("No active account found. Check the account number.")
            account_holder["account"] = account
            return number

        data = self._dialog(
            "Close customer account",
            [("account_number", "Account number to close (11 digits)")],
            validators={"account_number": validate_target},
        )
        if not data:
            return
        try:
            validate_target(data["account_number"])
            acc = account_holder["account"]
            balance = Decimal(acc["balance"])
            if balance != Decimal("0.00"):
                messagebox.showwarning(
                    "Cannot close account",
                    f"Withdraw or transfer the remaining balance ({money_text(balance)}) first.",
                )
                return
            if not messagebox.askyesno(
                "Confirm account closure",
                f"Close account {acc['account_number']} belonging to {acc['name']}?",
            ):
                return
            acc["active"] = False
            self.bank._record("ACCOUNT_CLOSED", acc["account_number"], balance_after=Decimal("0.00"))
            self._persist(lambda: (acc.update(active=True), self.bank.transactions.pop()))
            self.messagebox.showinfo("Account closed", "Account closed. The record is retained in the Closed Accounts section.")
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror("Could not close account", str(exc))

def launch_gui():
    import tkinter as tk
    root = tk.Tk()
    BankGUI(root)
    root.mainloop()

if __name__ == "__main__":
    import sys
    if "--console" in sys.argv:
        main()
    else:
        try:
            launch_gui()
        except ImportError as exc:
            raise SystemExit(f"Tkinter is unavailable. Run with --console for the text interface. Details: {exc}")

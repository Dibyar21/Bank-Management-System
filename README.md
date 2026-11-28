
<div align="center">

# 🏦 BANK MANAGEMENT SYSTEM

### A Python-Based Banking Application with Tkinter GUI and SQLite Database

![Python](https://img.shields.io/badge/Python-3.x-blue?logo=python)
![Tkinter](https://img.shields.io/badge/GUI-Tkinter-orange)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

A desktop-based banking application designed to simplify customer account management, banking transactions, and employee operations through a user-friendly graphical interface.

</div>

---

## 📌 Overview

The **Bank Management System** is a desktop application developed using Python, Tkinter, and SQLite. It provides a graphical interface for managing bank accounts, processing transactions, and handling employee operations.

The system includes employee authentication and role-based access, allowing employees to perform banking activities according to their assigned responsibilities.

It uses an SQLite database to store account details, employee information, and transaction records persistently.

---

## ✨ Features

### 🔐 Employee Authentication
- Secure employee login interface.
- Employee ID and password authentication.
- Role-based access control.
- Different access permissions for different employee roles.

### 👥 Customer Account Management
- Create new customer accounts.
- Update existing customer details.
- Search customer accounts.
- View active and closed accounts.
- Close customer accounts.

### 💳 Banking Operations
- Deposit money.
- Withdraw money.
- Transfer funds between accounts.
- View account statements.
- Maintain transaction history.

### 👨‍💼 Employee Management
- Add new employees.
- View employee details.
- Suspend employee accounts.
- Manage employee access according to roles.

### 🗄️ Database Management
- SQLite database integration.
- Persistent data storage.
- Structured database tables.
- Transaction record management.
- Database reset functionality.

### 🎨 User Interface
- Interactive Tkinter GUI.
- Organized dashboard.
- User-friendly navigation.
- Form validation and error handling.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| Tkinter | Graphical User Interface |
| SQLite | Database management |
| SQL | Database operations |
| Git & GitHub | Version control |

---

## 📸 Screenshots

### 🔐 Employee Login
![Employee Login](screenshots/login.png)

### 📊 Dashboard
![Dashboard](screenshots/dashboard.png)

### 👥 Account Management
![Account Management](screenshots/acc_management.png)

### 💳 Banking Transactions
![Banking Transactions](screenshots/transaction.png)

### 👨‍💼 Employee Management
![Employee Management](screenshots/emp_management.png)

> Add your actual project screenshots to the `screenshots` folder and use the matching filenames above.

---

## 📂 Project Structure

```text
Bank-Management-System/
│
├── bank_management_system.py
├── assets/
│   └── .gitignore
├── README.md
├── screenshots/
│   ├── login.png
│   ├── dashboard.png
│   ├── acc_management.png
│   ├── emp_management.png
│   └── transactions.png
│
└── .github/
    └── workflows/
        └── release.yml
```

> The database file may be generated automatically when the application runs. Avoid committing a database containing real customer information.

---

## ⚙️ Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/Bank-Management-System.git
```

### 2. Navigate to the Project Directory

```bash
cd Bank-Management-System
```

### 3. Run the Application

```bash
python bank_management_system.py
```

The application will launch its graphical login interface.

---

## 🗄️ Database Information

This project uses **SQLite** for database management.

The database stores information such as:

- Customer account details.
- Employee login information.
- Banking transactions.
- Account status and related records.

SQLite provides local database storage without requiring a separate database server.

---

## 🔄 Database Reset

The application includes a database reset option for administrative use.

- Resets operational data.
- Restores the default employee accounts.
- Helps prepare the application for a fresh demonstration.

**Important:** Resetting the database may permanently delete existing customer and transaction records. Always create a backup before performing this operation.

---

## 🔒 Security & Data Privacy

- Employee authentication is required to access the application.
- Role-based permissions help restrict employee operations.
- Input validation helps prevent invalid account details and transaction amounts.
- Do not upload real customer information, passwords, or private database records to a public repository.

---

## 🚀 Future Enhancements

- Improved security and password encryption.
- PDF bank statement generation.
- Advanced transaction analytics.
- Automated database backup.
- Enhanced reporting dashboard.
- Deployment as a portable Windows executable.

---

## 🤝 Contributing

Contributions, suggestions, and improvements are welcome!

1. Fork this repository.
2. Create a new branch.
3. Make your changes.
4. Commit your changes.
5. Submit a pull request.

---

## 👨‍💻 Author

**Dibyaranjan Jena**

GitHub: [Your GitHub Profile](https://github.com/Dibyar21)
---

<div align="center">

### ⭐ If you find this project useful, consider giving it a star!

**Built with Python ❤️**

</div>

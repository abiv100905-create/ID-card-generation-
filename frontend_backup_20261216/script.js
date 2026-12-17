
const API_URL = "http://127.0.0.1:8000";

const getToken = () => sessionStorage.getItem("aigonic_token");
const getRole = () => sessionStorage.getItem("aigonic_role");

async function apiFetch(endpoint, options = {}) {
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
    ...options.headers
  };

  const response = await fetch(API_URL + endpoint, {
    ...options,
    headers
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail || "Something went wrong");
  }

  return data;
}

function showMessage(id, message) {
  const element = document.getElementById(id);
  if (element) element.textContent = message;
}

function logout() {
  sessionStorage.removeItem("aigonic_token");
  sessionStorage.removeItem("aigonic_role");
  window.location.href = "home.html";
}

// LOGIN HANDLER
async function handleLogin(formId, usernameId, passwordId, messageId, expectedRole) {
  const form = document.getElementById(formId);
  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showMessage(messageId, "Checking login details...");

    try {
      const data = await apiFetch("/api/login", {
        method: "POST",
        body: JSON.stringify({
          username: document.getElementById(usernameId).value.trim(),
          password: document.getElementById(passwordId).value
        })
      });

      if (data.role !== expectedRole) {
        throw new Error("You are not authorized to access this login.");
      }

      sessionStorage.setItem("aigonic_token", data.access_token);
      sessionStorage.setItem("aigonic_role", data.role);

      window.location.href =
        expectedRole === "admin"
          ? "admin-dashboard.html"
          : "employee-dashboard.html";

    } catch (error) {
      showMessage(messageId, error.message);
    }
  });
}

// ADMIN LOGIN
handleLogin(
  "adminLoginForm",
  "adminUsername",
  "adminPassword",
  "adminLoginMessage",
  "admin"
);

// EMPLOYEE LOGIN
handleLogin(
  "employeeLoginForm",
  "employeeUsername",
  "employeePassword",
  "employeeLoginMessage",
  "employee"
);

// PAGE ACCESS CHECK
const page = window.location.pathname.split("/").pop();

if (page === "admin-dashboard.html" && getRole() !== "admin") {
  window.location.href = "admin-login.html";
}

if (page === "employee-dashboard.html" && getRole() !== "employee") {
  window.location.href = "employee-login.html";
}

// LOGOUT BUTTONS
document.getElementById("adminLogout")?.addEventListener("click", logout);
document.getElementById("employeeLogout")?.addEventListener("click", logout);

// ADMIN: CREATE EMPLOYEE ACCOUNT
document.getElementById("createAccountForm")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("accountMessage", "Creating employee account...");

  try {
    const data = await apiFetch("/api/admin/create-employee-account", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("newUsername").value.trim(),
        email: document.getElementById("newEmail").value.trim(),
        password: document.getElementById("newPassword").value
      })
    });

    showMessage("accountMessage", data.message);
    event.target.reset();
  } catch (error) {
    showMessage("accountMessage", error.message);
  }
});

// ADMIN: LOAD EMPLOYEES
async function loadEmployees() {
  const table = document.getElementById("employeeTable");
  if (!table) return;

  table.innerHTML = "<tr><td colspan='5'>Loading...</td></tr>";

  try {
    const employees = await apiFetch("/api/admin/employees");

    document.getElementById("employeeCount").textContent = employees.length;
    table.innerHTML = "";

    if (employees.length === 0) {
      table.innerHTML = "<tr><td colspan='5'>No employee records found.</td></tr>";
    } else {
      employees.forEach((employee) => {
        const row = document.createElement("tr");

        [
          employee.employee_id,
          employee.employee_name,
          employee.position,
          employee.joining_year,
          employee.phone_number
        ].forEach((value) => {
          const cell = document.createElement("td");
          cell.textContent = value ?? "-";
          row.appendChild(cell);
        });

        table.appendChild(row);
      });
    }

    showMessage("recordsMessage", `${employees.length} employee records found.`);
  } catch (error) {
    table.innerHTML = "<tr><td colspan='5'>Unable to load records.</td></tr>";
    showMessage("recordsMessage", error.message);
  }
}

document.getElementById("refreshEmployees")?.addEventListener("click", loadEmployees);

// ADMIN: EXPORT EXCEL
document.getElementById("exportExcel")?.addEventListener("click", async () => {
  showMessage("exportMessage", "Preparing Excel file...");

  try {
    const response = await fetch(API_URL + "/api/admin/export-excel", {
      headers: { Authorization: `Bearer ${getToken()}` }
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "Excel download failed");
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "AIGONIC_Employees.xlsx";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);

    showMessage("exportMessage", "Excel downloaded successfully!");
  } catch (error) {
    showMessage("exportMessage", error.message);
  }
});

// EMPLOYEE: DISPLAY ID CARD
function displayEmployeeCard(data) {
  document.getElementById("cardName").textContent = data.employee_name || "Employee";
  document.getElementById("cardPosition").textContent = data.position || "Employee";
  document.getElementById("cardEmployeeId").textContent = data.employee_id || "AIG-000000";
  document.getElementById("cardYear").textContent = data.joining_year || "----";
}

// EMPLOYEE:GENERATE ID
document.getElementById("employeeDetailsForm")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("generateMessage", "Generating your employee ID...");

  try {
    const data = await apiFetch("/api/employee/generate-id", {
      method: "POST",
      body: JSON.stringify({
        employee_name: document.getElementById("employeeName").value.trim(),
        position: document.getElementById("employeePosition").value.trim(),
        joining_year: Number(document.getElementById("joiningYear").value),
        dob: document.getElementById("dob").value,
        phone_number: document.getElementById("phoneNumber").value.trim(),
        address: document.getElementById("employeeAddress").value.trim(),
        additional_content: document.getElementById("additionalContent").value.trim()
      })
    });

    displayEmployeeCard(data);
    showMessage("generateMessage", data.message);
    showMessage("cardMessage", "Your ID card is ready!");
    event.target.reset();

  } catch (error) {
    showMessage("generateMessage", error.message);
  }
});

// EMPLOYEE: LOAD MY EXISTING ID
async function loadMyID() {
  if (page !== "employee-dashboard.html") return;

  try {
    const data = await apiFetch("/api/employee/my-id");
    displayEmployeeCard(data);
    showMessage("cardMessage", "Your saved employee ID is loaded.");
    showMessage("generateMessage", "Your ID card has already been generated.");
  } catch (error) {
    showMessage("cardMessage", "Complete your details to generate your ID card.");
  }
}

// PRINT ID CARD
document.getElementById("printCard")?.addEventListener("click", () => {
  window.print();
});

// INITIAL PAGE LOAD
if (page === "admin-dashboard.html" && getRole() === "admin") {
  loadEmployees();
}

if (page === "employee-dashboard.html" && getRole() === "employee") {
  loadMyID();
}

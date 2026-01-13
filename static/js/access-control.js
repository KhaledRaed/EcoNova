// js/access-control.js

function requireAuth() {
    const token = localStorage.getItem("token");
    if (!token) {
        window.location.href = "/login.html";
    }
}

function getPermissions() {
    try {
        return JSON.parse(localStorage.getItem("permissions")) || [];
    } catch {
        return [];
    }
}

function hasPermission(permission) {
    const permissions = getPermissions();
    return permissions.includes(permission);
}

function protectPage() {
    const pageSection = document.querySelector("[data-permission]");
    if (!pageSection) return;

    const requiredPermission = pageSection.dataset.permission;
    if (!hasPermission(requiredPermission)) {
        window.location.href = "./403.html";
    }
}

function applyPermissions() {
    const permissions = getPermissions();

    document.querySelectorAll("[data-permission]").forEach(el => {
        const required = el.dataset.permission;
        if (!permissions.includes(required)) {
            el.style.display = "none";
        }
    });
}

function logout() {
    localStorage.removeItem("token");
    localStorage.removeItem("role");
    localStorage.removeItem("permissions");

    window.location.href = "/login.html";
}


requireAuth();
protectPage();
applyPermissions();

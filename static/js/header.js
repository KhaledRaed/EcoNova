document.addEventListener("DOMContentLoaded", () => {
    const header = document.querySelector(".header");
    const menuToggle = document.querySelector(".mobile-menu-toggle");
    const navSections = document.querySelector(".nav-sections");
    const navLinks = document.querySelectorAll(".nav-section");

    // 1. Scroll Effect
    const handleScroll = () => {
        if (window.scrollY > 10) {
            header.classList.add("scrolled");
        } else {
            header.classList.remove("scrolled");
        }
    };

    // 2. Mobile Menu Toggle
    const toggleMenu = () => {
        const isActive = navSections.classList.toggle("active");
        menuToggle.classList.toggle("active");
        document.body.classList.toggle("menu-open", isActive);
        
        menuToggle.setAttribute("aria-expanded", isActive);
    };

    // 3. Close menu when clicking a link (Important for UX)
    navLinks.forEach(link => {
        link.addEventListener("click", () => {
            if (navSections.classList.contains("active")) {
                toggleMenu();
            }
        });
    });

    // 4. Update Header Height Variable
    function updateHeaderHeight() {
        if (header) {
            const height = header.offsetHeight;
            document.documentElement.style.setProperty("--header-height", `${height}px`);
        }
    }

    // Event Listeners
    menuToggle.addEventListener("click", toggleMenu);
    window.addEventListener("scroll", handleScroll);
    window.addEventListener("resize", () => {
        updateHeaderHeight();
        if (window.innerWidth > 900 && navSections.classList.contains("active")) {
            toggleMenu();
        }
    });

    // Initial Run
    updateHeaderHeight();
    handleScroll();
});
document.addEventListener("DOMContentLoaded", () => {
    const yearEl = document.getElementById('current-year');
    if (yearEl) {
        yearEl.textContent = new Date().getFullYear();
    }

    const observerOptions = {
        threshold: 0.1,
        rootMargin: "0px 0px -50px 0px"
    };

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                observer.unobserve(entry.target);
            }
        });
    }, observerOptions);

    document.querySelectorAll('.solution-card').forEach(card => {
        observer.observe(card);
    });
});

// ---------- Smart Glow ----------
function smartGlow() {
    document.querySelectorAll(".solution-card").forEach(card => {
        card.addEventListener("mousemove", e => {
            const r = card.getBoundingClientRect();
            card.style.setProperty("--x", `${e.clientX - r.left}px`);
            card.style.setProperty("--y", `${e.clientY - r.top}px`);
        });

        // Add click handler to navigate via the link inside
        card.addEventListener("click", e => {
            const link = card.querySelector(".solution-link");
            if (link && link.href) {
                window.location.href = link.href;
            }
        });

        // Make the card clickable (pointer style)
        card.style.cursor = "pointer";
    });
}
smartGlow();

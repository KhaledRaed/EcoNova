// ./js/ux.js
(() => {
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // ---------- Lenis (Smooth Scroll) ----------
    let lenis = null;
    if (!prefersReduced && window.Lenis) {
        lenis = new Lenis({
            smoothWheel: true,
            duration: 1.1,
            wheelMultiplier: 1.0,
            touchMultiplier: 1.2,
        });

        function raf(time) {
            lenis.raf(time);
            requestAnimationFrame(raf);
        }
        requestAnimationFrame(raf);
    }

    // ---------- GSAP Setup ----------
    if (window.gsap) {
        gsap.registerPlugin(ScrollTrigger);

        // Make ScrollTrigger work nicely with smooth scrolling
        if (lenis) {
            lenis.on("scroll", ScrollTrigger.update);
            gsap.ticker.add((time) => lenis.raf(time * 1000));
            gsap.ticker.lagSmoothing(0);
        }
    }

    // ---------- Hero Cinematic ----------
    function heroCinematic() {
        const title = document.querySelector(".home-title");
        const subtitle = document.querySelector(".home-subtitle");
        const btn = document.querySelector(".home-button");
        const img = document.querySelector(".home-image img");

        if (!title || !window.gsap || prefersReduced) return;

        // SplitType for text reveal
        const split = new SplitType(title, { types: "words,chars" });

        gsap.set(split.chars, { y: 28, opacity: 0, rotateX: 35, transformOrigin: "50% 50% -20px" });
        gsap.set([subtitle, btn], { y: 16, opacity: 0 });
        if (img) gsap.set(img, { y: 18, opacity: 0, scale: 0.98 });

        const tl = gsap.timeline({ defaults: { ease: "power3.out" } });
        tl.to(split.chars, {
            y: 0,
            opacity: 1,
            rotateX: 0,
            duration: 0.75,
            stagger: 0.012,
        })
            .to(subtitle, { y: 0, opacity: 1, duration: 0.55 }, "-=0.35")
            .to(btn, { y: 0, opacity: 1, duration: 0.5 }, "-=0.35")
            .to(img, { y: 0, opacity: 1, scale: 1, duration: 0.8 }, "-=0.55");

        // Parallax image on scroll (subtle corporate)
        if (img) {
            gsap.to(img, {
                y: -18,
                ease: "none",
                scrollTrigger: {
                    trigger: "#home",
                    start: "top top",
                    end: "bottom top",
                    scrub: 0.8,
                },
            });
        }
    }

    // ---------- Section reveals ----------
    function sectionReveals() {
        if (!window.gsap || prefersReduced) return;

        // Cards stagger in
        const cards = gsap.utils.toArray(".solution-card");
        if (cards.length) {
            gsap.set(cards, { y: 22, opacity: 0 });
            gsap.to(cards, {
                y: 0,
                opacity: 1,
                duration: 0.75,
                stagger: 0.08,
                ease: "power3.out",
                scrollTrigger: {
                    trigger: "#Categories",
                    start: "top 70%",
                },
            });
        }

        // Section header reveal
        const header = document.querySelector("#Categories .section-header");
        if (header) {
            gsap.fromTo(
                header,
                { y: 18, opacity: 0 },
                {
                    y: 0,
                    opacity: 1,
                    duration: 0.7,
                    ease: "power3.out",
                    scrollTrigger: { trigger: header, start: "top 80%" },
                }
            );
        }
    }

    // ---------- 3D Tilt Hover (Cards) ----------
    function tiltCards() {
        const cards = document.querySelectorAll(".solution-card");
        if (!cards.length) return;

        cards.forEach((card) => {
            let rafId = null;

            function onMove(e) {
                if (prefersReduced) return;
                const rect = card.getBoundingClientRect();
                const x = (e.clientX - rect.left) / rect.width;
                const y = (e.clientY - rect.top) / rect.height;

                const rotY = (x - 0.5) * 10;
                const rotX = -(y - 0.5) * 10;

                cancelAnimationFrame(rafId);
                rafId = requestAnimationFrame(() => {
                    card.style.transform = `translateY(-8px) rotateX(${rotX}deg) rotateY(${rotY}deg)`;
                });
            }

            function onLeave() {
                card.style.transform = "";
            }

            card.addEventListener("mousemove", onMove);
            card.addEventListener("mouseleave", onLeave);
        });
    }

    // ---------- Tooltips ----------
    function tooltips() {
        if (!window.tippy) return;

        // Example: tooltips on icons
        document.querySelectorAll(".icon-wrapper i").forEach((icon) => {
            const label = icon.className.includes("chart")
                ? "Analytics"
                : icon.className.includes("network")
                    ? "Connectivity"
                    : icon.className.includes("cloud")
                        ? "Cloud insights"
                        : "Compliance";

            tippy(icon, {
                content: label,
                animation: "scale",
                duration: [150, 120],
                placement: "top",
            });
        });
    }

    // ---------- Subtle Particles (Hero only) ----------
    async function heroParticles() {
        if (prefersReduced || !window.tsParticles) return;

        const hero = document.querySelector("#home");
        if (!hero) return;

        // Create container
        let holder = document.getElementById("hero-particles");
        if (!holder) {
            holder = document.createElement("div");
            holder.id = "hero-particles";
            hero.prepend(holder);
        }

        await tsParticles.load("hero-particles", {
            fullScreen: { enable: false },
            background: { color: "transparent" },
            fpsLimit: 60,
            particles: {
                number: { value: 30, density: { enable: true, area: 900 } },
                color: { value: ["#2D4A47", "#3D6B6B", "#4A8B8B"] },
                opacity: { value: 0.12 },
                size: { value: { min: 1, max: 3 } },
                move: { enable: true, speed: 0.6, outModes: { default: "out" } },
                links: { enable: true, distance: 140, opacity: 0.08, width: 1 },
            },
            interactivity: {
                events: { onHover: { enable: true, mode: "repulse" } },
                modes: { repulse: { distance: 90, duration: 0.25 } },
            },
            detectRetina: true,
        });
    }

    // ---------- Magnetic Buttons ----------
    function magneticButtons() {
        const buttons = document.querySelectorAll(".home-button, .nav-cta");

        buttons.forEach(btn => {
            btn.addEventListener("mousemove", e => {
                const rect = btn.getBoundingClientRect();
                const x = e.clientX - rect.left - rect.width / 2;
                const y = e.clientY - rect.top - rect.height / 2;

                gsap.to(btn, {
                    x: x * 0.2,
                    y: y * 0.2,
                    duration: 0.3,
                    ease: "power3.out"
                });
            });

            btn.addEventListener("mouseleave", () => {
                gsap.to(btn, { x: 0, y: 0, duration: 0.4, ease: "power3.out" });
            });
        });
    }

    // ---------- Page Transitions ----------
    function pageTransitions() {
        if (!window.barba || prefersReduced) return;

        barba.init({
            transitions: [{
                leave({ current }) {
                    return gsap.to(current.container, {
                        opacity: 0,
                        y: -20,
                        duration: 0.4,
                        ease: "power2.inOut"
                    });
                },
                enter({ next }) {
                    return gsap.from(next.container, {
                        opacity: 0,
                        y: 20,
                        duration: 0.4,
                        ease: "power2.out"
                    });
                }
            }]
        });
    }

    // ---------- Variable Font Authority ----------
    function textAuthority() {
        const title = document.querySelector(".home-title");
        if (!title || prefersReduced) return;

        gsap.to(title, {
            fontVariationSettings: "'wght' 800",
            scrollTrigger: {
                trigger: "#home",
                start: "top top",
                end: "bottom top",
                scrub: true
            }
        });
    }

    // ---------- Category Page Animations ----------
    function categoryPageUX() {
        const title = document.querySelector(".category-title");
        const cards = document.querySelectorAll(".card");

        if (title && window.SplitType) {
            const split = new SplitType(title, { types: "words" });
            gsap.from(split.words, {
                y: 30,
                opacity: 0,
                stagger: 0.08,
                duration: 0.7,
                ease: "power3.out",
            });
        }

        if (cards.length) {
            gsap.from(cards, {
                y: 40,
                opacity: 0,
                stagger: 0.12,
                duration: 0.7,
                ease: "power3.out",
                scrollTrigger: {
                    trigger: ".cards-section",
                    start: "top 80%",
                },
            });
        }
    }


    // ---------- Run ----------
    document.addEventListener("DOMContentLoaded", () => {
        heroCinematic();
        sectionReveals();
        tiltCards();
        tooltips();
        heroParticles();
        magneticButtons();
        pageTransitions();
        textAuthority();
        categoryPageUX();
    });
})();

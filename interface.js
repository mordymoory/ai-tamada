(() => {
    const opening = document.querySelector(".opening");
    if (!opening || opening.dataset.ready) return;
    opening.dataset.ready = "true";
    for (const shape of opening.querySelectorAll(".rosette, .orbit")) {
        const count = shape.classList.contains("orbit") ? 30 : 6;
        for (let i = 0; i < count; i++) {
            const ring = document.createElement("i");
            ring.style.setProperty("--angle", (i * 180 / count) + "deg");
            shape.append(ring);
        }
    }
    const field = () => document.querySelector("[data-testid=stForm] textarea");
    opening.addEventListener("click", event => {
        const link = event.target.closest("a");
        const example = event.target.closest(".repertoire button");
        if (!link && !example) return;
        const target = document.querySelector(example ? "#create" : link.hash);
        if (!target) return;
        event.preventDefault();
        const input = field();
        if (example && input) {
            const text = example.previousElementSibling.textContent;
            const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
            const previous = input.value.trim();
            const wasExample = Array.from(opening.querySelectorAll(".repertoire p"))
                .some(paragraph => paragraph.textContent === previous);
            if (previous && !wasExample && !confirm("Заменить ваше описание выбранным примером?")) return;
            setter.call(input, text);
            input.dispatchEvent(new Event("input", { bubbles: true }));
        }
        if (target.id === "create") input?.focus({ preventScroll: true });
        target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
    });
})();

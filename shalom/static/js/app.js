document.addEventListener('DOMContentLoaded', function() {
    // Suaves animaciones de entrada (fade-in / slide-up) en páginas autenticadas
    var targets = document.querySelectorAll('.card, .dashboard-panel, .stat-card, .table, .alert');
    if (!targets.length || typeof IntersectionObserver === 'undefined') return;

    function reveal(el) {
        el.style.opacity = '1';
        el.style.transform = 'translateY(0)';
    }

    var io = new IntersectionObserver(function(entries) {
        entries.forEach(function(entry) {
            if (entry.isIntersecting) {
                reveal(entry.target);
                io.unobserve(entry.target);
            }
        });
    }, { threshold: 0 });

    targets.forEach(function(el) {
        if (el.dataset.animated) return;
        el.dataset.animated = 'true';
        el.style.opacity = '0';
        el.style.transform = 'translateY(18px)';
        el.style.transition = 'opacity .7s ease, transform .7s ease';

        var rect = el.getBoundingClientRect();
        if (rect.top < window.innerHeight && rect.bottom > 0) {
            requestAnimationFrame(function() { reveal(el); });
        } else {
            io.observe(el);
        }
    });
});

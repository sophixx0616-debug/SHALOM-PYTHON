/* SHALOM — confirmaciones y alertas con el diseño del sitio.
   Cualquier formulario con data-confirm-title usa este diálogo en lugar del
   confirm() nativo. También expone window.shalomAlert / window.shalomConfirm
   para que los scripts de las plantillas mantengan la misma estética. */
(function () {
    'use strict';

    var THEME_CLASSES = {
        popup: 'shalom-swal',
        title: 'shalom-swal-title',
        htmlContainer: 'shalom-swal-text',
        confirmButton: 'shalom-swal-confirm',
        cancelButton: 'shalom-swal-cancel'
    };

    function withTheme(options) {
        var settings = Object.assign({}, options || {});
        settings.customClass = Object.assign({}, THEME_CLASSES, settings.customClass || {});
        return settings;
    }

    function hasSwal() {
        return typeof window.Swal !== 'undefined' && typeof window.Swal.fire === 'function';
    }

    window.shalomAlert = function (options) {
        if (!hasSwal()) {
            return Promise.resolve({ isConfirmed: false, isDismissed: true });
        }
        return window.Swal.fire(withTheme(options));
    };

    window.shalomConfirm = function (options) {
        var settings = Object.assign({
            showCancelButton: true,
            confirmButtonText: 'Sí, continuar',
            cancelButtonText: 'Cancelar',
            buttonsStyling: false,
            reverseButtons: true,
            focusCancel: true
        }, options || {});
        return window.shalomAlert(settings);
    };

    document.addEventListener('DOMContentLoaded', function () {
        var forms = document.querySelectorAll('form[data-confirm-title]');

        forms.forEach(function (form) {
            form.addEventListener('submit', function (event) {
                // El segundo submit (disparado por requestSubmit) ya está validado.
                if (form.dataset.confirmed === 'true') {
                    return;
                }

                event.preventDefault();

                var title = form.dataset.confirmTitle || '¿Continuar?';
                var text = form.dataset.confirmText || '';
                var icon = form.dataset.confirmIcon || 'question';
                var confirmText = form.dataset.confirmButton || 'Sí, continuar';
                var cancelText = form.dataset.cancelButton || 'Cancelar';

                function submitForm() {
                    form.dataset.confirmed = 'true';
                    if (typeof form.requestSubmit === 'function') {
                        form.requestSubmit();
                    } else {
                        form.submit();
                    }
                }

                if (!hasSwal()) {
                    if (window.confirm(title + (text ? '\n\n' + text : ''))) {
                        submitForm();
                    }
                    return;
                }

                window.shalomConfirm({
                    title: title,
                    text: text,
                    icon: icon,
                    confirmButtonText: confirmText,
                    cancelButtonText: cancelText
                }).then(function (result) {
                    if (result.isConfirmed) {
                        submitForm();
                    }
                });
            });
        });
    });
})();

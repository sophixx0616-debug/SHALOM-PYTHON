/* Filtra las especialistas según el servicio seleccionado. */
(function () {
  function normalize(value) {
    return (value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  function setup(serviceId, workerId) {
    var serviceSelect = document.getElementById(serviceId);
    var workerSelect = document.getElementById(workerId);
    if (!serviceSelect || !workerSelect) {
      return;
    }

    var hint = document.getElementById(workerId + 'Hint');

    function allowedCategories() {
      var option = serviceSelect.options[serviceSelect.selectedIndex];
      if (!option || !option.value) {
        return { category: '', name: '' };
      }
      return {
        category: option.getAttribute('data-category'),
        name: option.getAttribute('data-name')
      };
    }

    function apply(keepSelected) {
      var current = allowedCategories();
      var category = normalize(current.category);
      var serviceName = normalize(current.name);
      var selected = workerSelect.value;
      var visible = 0;

      Array.prototype.forEach.call(workerSelect.options, function (option) {
        if (!option.value) {
          option.hidden = false;
          option.disabled = false;
          return;
        }

        var categories = (option.getAttribute('data-categories') || '')
          .split('|')
          .map(normalize)
          .filter(Boolean);
        var specialty = normalize(option.getAttribute('data-specialty'));

        // Especialistas en peinados también atienden los servicios de peinado.
        var handlesHairStyle =
          serviceName.indexOf('peinado') !== -1 && specialty.indexOf('peinado') !== -1;

        // Sin categorías reconocidas: se muestra siempre (especialista personalizada).
        var matches =
          !category ||
          !categories.length ||
          categories.indexOf(category) !== -1 ||
          handlesHairStyle;
        option.hidden = !matches;
        option.disabled = !matches;
        if (matches) {
          visible += 1;
        }
      });

      if (!keepSelected && selected) {
        var current = Array.prototype.find.call(workerSelect.options, function (option) {
          return option.value === selected;
        });
        if (current && current.hidden) {
          workerSelect.value = '';
        }
      }

      if (hint) {
        hint.hidden = !category || visible > 0;
      }
    }

    serviceSelect.addEventListener('change', function () {
      apply(false);
    });

    // En modo edición se conserva la especialista actual aunque el filtro no la liste.
    apply(true);
  }

  setup('serviceSel', 'workerSel');
  setup('adminServiceSel', 'adminWorkerSel');
})();

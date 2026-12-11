// CampusResale – small bits of progressive enhancement (the site also works without JavaScript).
(function () {
  // auto-hide flash messages
  document.querySelectorAll('.toast-stack .alert').forEach(function (el) {
    setTimeout(function () { el.classList.remove('show'); setTimeout(function () { el.remove(); }, 300); }, 5500);
  });

  // confirm before dangerous actions: <button data-confirm="Delete this?">
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-confirm]');
    if (b && !window.confirm(b.getAttribute('data-confirm'))) { e.preventDefault(); }
  });

  // show / hide password
  document.querySelectorAll('[data-toggle-password]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var input = document.querySelector(btn.getAttribute('data-toggle-password'));
      input.type = input.type === 'password' ? 'text' : 'password';
      btn.textContent = input.type === 'password' ? 'Show' : 'Hide';
    });
  });

  // product gallery
  var main = document.getElementById('galleryMain');
  document.querySelectorAll('[data-gallery-src]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      main.innerHTML = '<img alt="Product photo" src="' + btn.getAttribute('data-gallery-src') + '">';
      document.querySelectorAll('[data-gallery-src]').forEach(function (b) { b.classList.remove('on'); });
      btn.classList.add('on');
    });
  });

  // image upload preview + limit
  var fileInput = document.getElementById('imagesInput');
  if (fileInput) {
    var max = parseInt(fileInput.getAttribute('data-max'), 10) || 5;
    fileInput.addEventListener('change', function () {
      var grid = document.getElementById('previewGrid');
      grid.innerHTML = '';
      var files = Array.prototype.slice.call(fileInput.files);
      var allowed = parseInt(fileInput.getAttribute('data-allowed'), 10);
      if (!isNaN(allowed)) { max = allowed; }
      if (files.length > max) {
        alert('You can add up to ' + max + ' images here.');
        fileInput.value = '';
        return;
      }
      files.forEach(function (f) {
        var img = document.createElement('img');
        img.src = URL.createObjectURL(f);
        img.alt = f.name;
        grid.appendChild(img);
      });
    });
  }

  // sell form: show rental fields only for "rent"
  var typeSel = document.getElementById('listingType');
  if (typeSel) {
    var rentBox = document.getElementById('rentFields');
    var priceLabel = document.getElementById('priceLabel');
    var sync = function () {
      var rent = typeSel.value === 'rent';
      rentBox.classList.toggle('d-none', !rent);
      priceLabel.textContent = rent ? 'Rental price (₹)' : 'Price (₹)';
    };
    typeSel.addEventListener('change', sync);
    sync();
  }

  // scroll chat to newest message
  var chat = document.getElementById('chatBody');
  if (chat) { chat.scrollTop = chat.scrollHeight; }
})();

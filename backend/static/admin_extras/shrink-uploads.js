/*
 * The backend runs as a Vercel function, which rejects any request over
 * 4.5 MB (413 FUNCTION_PAYLOAD_TOO_LARGE). Phone photos are often bigger,
 * so this shrinks large JPEG/PNG/WebP images in the browser as soon as
 * they are picked, and stops a form whose files are still too big before
 * it is sent, with a message instead of Vercel's error page.
 */
(function () {
  'use strict';

  var MAX_SIDE = 2400;              // px, longest edge after resizing
  var QUALITY = 0.85;               // JPEG/WebP quality
  var SHRINK_ABOVE = 1.5 * 1024 * 1024;
  var FORM_LIMIT = 4 * 1024 * 1024; // leaves room under Vercel's 4.5 MB for the other fields
  var SHRINKABLE = ['image/jpeg', 'image/png', 'image/webp'];
  var pending = 0;

  function mb(bytes) { return (bytes / 1024 / 1024).toFixed(1) + ' MB'; }

  function loadBitmap(file) {
    if (window.createImageBitmap) {
      // imageOrientation keeps phone photos the right way up.
      return createImageBitmap(file, { imageOrientation: 'from-image' })
        .catch(function () { return createImageBitmap(file); });
    }
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = reject;
      img.src = URL.createObjectURL(file);
    });
  }

  function shrink(file) {
    return loadBitmap(file).then(function (img) {
      var w = img.width, h = img.height;
      var scale = Math.min(1, MAX_SIDE / Math.max(w, h));
      var canvas = document.createElement('canvas');
      canvas.width = Math.round(w * scale);
      canvas.height = Math.round(h * scale);
      canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
      // PNGs become JPEGs unless WebP keeps transparency; photos don't need it.
      var type = file.type === 'image/webp' ? 'image/webp' : 'image/jpeg';
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          if (!blob || blob.size >= file.size) { resolve(file); return; }
          var name = file.name;
          if (type === 'image/jpeg') name = name.replace(/\.(png|webp|jpe?g)$/i, '') + '.jpg';
          resolve(new File([blob], name, { type: type, lastModified: Date.now() }));
        }, type, QUALITY);
      });
    });
  }

  function note(input, text) {
    var id = (input.id || input.name) + '-shrink-note';
    var el = document.getElementById(id);
    if (!el) {
      el = document.createElement('div');
      el.id = id;
      el.className = 'help';
      input.insertAdjacentElement('afterend', el);
    }
    el.textContent = text;
  }

  function onChange(event) {
    var input = event.target;
    if (!input || input.type !== 'file' || !input.files || !input.files.length) return;
    if (typeof DataTransfer === 'undefined') return;
    var files = Array.prototype.slice.call(input.files);
    var needs = files.some(function (f) {
      return SHRINKABLE.indexOf(f.type) !== -1 && f.size > SHRINK_ABOVE;
    });
    if (!needs) return;

    pending++;
    note(input, 'Shrinking image for upload...');
    Promise.all(files.map(function (f) {
      if (SHRINKABLE.indexOf(f.type) === -1 || f.size <= SHRINK_ABOVE) return f;
      return shrink(f).catch(function () { return f; });
    })).then(function (out) {
      var dt = new DataTransfer();
      out.forEach(function (f) { dt.items.add(f); });
      input.files = dt.files;
      var before = files.reduce(function (s, f) { return s + f.size; }, 0);
      var after = out.reduce(function (s, f) { return s + f.size; }, 0);
      note(input, 'Image resized for upload: ' + mb(before) + ' → ' + mb(after) + '.');
    }).finally(function () { pending--; });
  }

  function onSubmit(event) {
    var form = event.target;
    if (!form || form.enctype !== 'multipart/form-data') return;
    if (pending > 0) {
      event.preventDefault();
      alert('An image is still being resized. Wait a moment, then save again.');
      return;
    }
    var total = 0;
    Array.prototype.forEach.call(form.querySelectorAll('input[type=file]'), function (input) {
      Array.prototype.forEach.call(input.files || [], function (f) { total += f.size; });
    });
    if (total > FORM_LIMIT) {
      event.preventDefault();
      alert('The files on this form add up to ' + mb(total) + ', and the server accepts at most '
        + mb(FORM_LIMIT) + ' per save. Use a smaller file, or upload fewer files per save.');
    }
  }

  document.addEventListener('change', onChange, true);
  document.addEventListener('submit', onSubmit, true);
})();

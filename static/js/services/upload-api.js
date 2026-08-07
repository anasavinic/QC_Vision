/**
 * Upload API — same POST /upload endpoint via XHR.
 */
(function (global) {
  "use strict";

  /**
   * @param {object} options
   * @param {string} options.url
   * @param {File} options.file
   * @param {function} [options.onProgress]
   * @param {function} [options.onUploadComplete]
   * @param {function} options.onDone
   * @param {function} options.onError
   */
  function uploadSpreadsheet(options) {
    var opts = options || {};
    var data = new FormData();
    data.append("file", opts.file, opts.file.name);

    var xhr = new XMLHttpRequest();
    xhr.open("POST", opts.url, true);
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");

    xhr.upload.onprogress = function (e) {
      if (!e.lengthComputable || typeof opts.onProgress !== "function") return;
      var pct = Math.max(
        0,
        Math.min(100, Math.round((e.loaded / e.total) * 100))
      );
      opts.onProgress(pct, e);
    };

    xhr.upload.onload = function () {
      if (typeof opts.onUploadComplete === "function") opts.onUploadComplete();
    };

    xhr.onerror = function () {
      if (typeof opts.onError === "function") {
        opts.onError(new Error("network"));
      }
    };

    xhr.onload = function () {
      if (typeof opts.onDone === "function") {
        opts.onDone({
          status: xhr.status,
          responseText: xhr.responseText || "",
          responseURL: xhr.responseURL || "",
          xhr: xhr,
        });
      }
    };

    xhr.send(data);
    return xhr;
  }

  global.QCUploadApi = {
    uploadSpreadsheet: uploadSpreadsheet,
  };
})(window);

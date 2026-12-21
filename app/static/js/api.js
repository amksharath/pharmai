/* Small fetch wrapper for the PharmAI API. Every call sends the marker header the server
   requires, and a 401 on a logged-in page sends the browser back to the login page. */
(function () {
  'use strict';

  function call(method, url, body) {
    var opts = {
      method: method,
      credentials: 'same-origin',
      headers: { 'X-PharmAI': '1', 'Accept': 'application/json' }
    };
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    return fetch(url, opts).then(function (resp) {
      return resp.json().catch(function () { return {}; }).then(function (data) {
        data.status = resp.status;
        if (resp.status === 401 && window.location.pathname !== '/login') {
          window.location.href = '/login';
        }
        return data;
      });
    });
  }

  window.api = {
    get: function (url) { return call('GET', url); },
    post: function (url, body) { return call('POST', url, body === undefined ? {} : body); },
    put: function (url, body) { return call('PUT', url, body === undefined ? {} : body); }
  };
})();

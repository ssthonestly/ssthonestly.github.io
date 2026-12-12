// Shows the next open NSET round on any page that has the dates block.
// Dates come from /rounds.json, which a daily GitHub Action keeps in step
// with SST's official admission page; the dates written into the HTML are
// only a fallback.
(function () {
  var title = document.getElementById("dates-countdown");
  var list = document.getElementById("dates-line");
  var note = document.getElementById("rounds-note");
  var checked = document.getElementById("checked-date");
  if (!title || !list || !note) return;
  var OFFICIAL = '<a href="https://www.scaler.com/school-of-technology/admission/">official admission page</a>';
  var dayFmt = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
  var timeFmt = new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit" });
  var longFmt = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "long", year: "numeric" });

  function at(iso) { return new Date(iso.length === 10 ? iso + "T12:00:00+05:30" : iso); }

  function headline(round) {
    var days = Math.floor((at(round.applyBy) - new Date()) / 86400000);
    var when = days >= 2 ? "closes in " + days + " days" : days === 1 ? "closes tomorrow" : "closes today";
    return "The " + round.name + " round " + when;
  }

  function noRoundYet() {
    title.textContent = "The next round's dates aren't out yet.";
    list.hidden = true;
    note.innerHTML = "Scaler posts them on the " + OFFICIAL + ". You can still get the code now, so it's ready when applications open.";
  }

  function item(date, label, isDeadline) {
    var li = document.createElement("li");
    var d = document.createElement("span");
    var e = document.createElement("span");
    d.className = "d";
    e.className = "e";
    if (isDeadline) {
      li.className = "is-deadline";
      var mark = document.createElement("mark");
      mark.textContent = date;
      d.appendChild(mark);
    } else {
      d.textContent = date;
    }
    e.textContent = label;
    li.appendChild(d);
    li.appendChild(e);
    return li;
  }

  function render(data) {
    var now = new Date();
    if (data.checked && checked) checked.textContent = longFmt.format(at(data.checked));
    var upcoming = (data.rounds || [])
      .filter(function (r) { return at(r.applyBy) > now; })
      .sort(function (a, b) { return at(a.applyBy) - at(b.applyBy); });
    if (!upcoming.length) return noRoundYet();

    var next = upcoming[0];
    var items = [item(dayFmt.format(at(next.applyBy)) + ", " + timeFmt.format(at(next.applyBy)), "Applications close", true)];
    if (next.nset) items.push(item(dayFmt.format(at(next.nset)), "NSET"));
    if (next.result) items.push(item(dayFmt.format(at(next.result)), "NSET result"));
    if (next.interviewsFrom) items.push(item("From " + dayFmt.format(at(next.interviewsFrom)), "Interviews"));
    if (next.finalOffer) items.push(item(dayFmt.format(at(next.finalOffer)), "Final offer"));
    if (data.classesStart) items.push(item(data.classesStart, "Classes start"));

    title.textContent = headline(next) + ".";
    list.replaceChildren.apply(list, items);
    list.style.setProperty("--rest", items.length - 1);
    list.hidden = false;
    var later = upcoming.slice(1).map(function (r) {
      return r.name + " (apply by " + dayFmt.format(at(r.applyBy)) + ")";
    });
    note.innerHTML = (later.length ? "Later rounds: " + later.join(", ") + ". " : "More rounds may follow. ") +
      "Dates go up on the " + OFFICIAL + ".";
  }

  fetch("/rounds.json", { cache: "no-cache" })
    .then(function (response) { return response.ok ? response.json() : Promise.reject(response.status); })
    .then(render)
    .catch(function () {
      var fallback = { name: "January", applyBy: "2027-01-09T23:59:00+05:30" };
      if (at(fallback.applyBy) > new Date()) title.textContent = headline(fallback) + ".";
      else noRoundYet();
    });
})();

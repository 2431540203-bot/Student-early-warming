// Tương tác nhỏ, không phụ thuộc thư viện ngoài.
document.addEventListener("DOMContentLoaded", function () {
  // Tự submit khi đổi bộ lọc
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () {
      if (el.form) el.form.submit();
    });
  });

  // Đóng sidebar trên mobile khi bấm ra ngoài
  const sidebar = document.getElementById("sidebar");
  const scrim = document.getElementById("scrim");
  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("open");
    if (scrim) scrim.classList.add("hide");
  }
  document.addEventListener("click", function (e) {
    if (!sidebar || !sidebar.classList.contains("open")) return;
    if (sidebar.contains(e.target)) return;
    if (e.target.closest(".nav-toggle")) return;
    closeSidebar();
  });
  // Bấm ESC để đóng menu mobile
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeSidebar();
  });

  // Xác nhận trước khi đổi trạng thái tài khoản
  document.querySelectorAll("form[action*='/toggle']").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!confirm("Thay đổi trạng thái hoạt động của tài khoản này?")) e.preventDefault();
    });
  });
});

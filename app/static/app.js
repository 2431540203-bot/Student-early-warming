// Tương tác nhỏ, không phụ thuộc thư viện ngoài.
document.addEventListener("DOMContentLoaded", function () {
  // Tự submit khi đổi bộ lọc
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () {
      if (el.form) el.form.submit();
    });
  });

  // Đóng sidebar trên mobile khi bấm ra ngoài
  document.addEventListener("click", function (e) {
    const sidebar = document.getElementById("sidebar");
    if (!sidebar || !sidebar.classList.contains("open")) return;
    if (sidebar.contains(e.target)) return;
    if (e.target.closest(".nav-toggle")) return;
    sidebar.classList.remove("open");
  });

  // Xác nhận trước khi đổi trạng thái tài khoản
  document.querySelectorAll("form[action*='/toggle']").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!confirm("Thay đổi trạng thái hoạt động của tài khoản này?")) e.preventDefault();
    });
  });
});

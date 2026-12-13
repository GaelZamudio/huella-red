const drawer = document.getElementById("navigation-drawer");
const rail = document.querySelector(".navigation-rail");
const openMenu = document.getElementById("open-navigation");
const closeMenu = document.getElementById("close-navigation");
const mobileMenu = matchMedia("(max-width: 820px)");

function positionMenu() {
  if (mobileMenu.matches) {
    drawer.append(rail);
  } else {
    if (drawer.open) drawer.close();
    drawer.after(rail);
  }
}

if (typeof drawer.showModal === "function") {
  document.documentElement.classList.add("drawer-enabled");
  positionMenu();
  mobileMenu.addEventListener("change", positionMenu);
  openMenu.addEventListener("click", () => {
    drawer.showModal();
    closeMenu.focus();
  });
  closeMenu.addEventListener("click", () => drawer.close());
  drawer.addEventListener("click", event => {
    if (event.target === drawer && event.clientX >= drawer.getBoundingClientRect().right) drawer.close();
  });
}

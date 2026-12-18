{
  self,
  pkgs,
  ...
}:
let
  vmTest = pkgs.testers.nixosTest {
    name = "nix-shell-gui-module";
    nodes.machine = {
      imports = [ self.nixosModules.default ];
      system.stateVersion = "26.05";
      services.nix-shell-gui.enable = true;
    };
    testScript = ''
      start_all()
      machine.wait_for_unit("multi-user.target")
      path = machine.succeed("command -v nix-shell-gui").strip()
      assert path.startswith("/nix/store/"), path
      assert path.endswith("/bin/nix-shell-gui"), path
    '';
  };

  aarch64 = self.packages.aarch64-linux.default;
  aarch64Closure = pkgs.closureInfo { rootPaths = [ aarch64 ]; };
in
{
  # INVENTORY: flake.2.5
  flake-2-5 =
    pkgs.runCommand "check-nix-shell-gui-aarch64"
      {
        nativeBuildInputs = [ pkgs.nix ];
      }
      ''
        test "${aarch64.system}" = "aarch64-linux"
        test -x ${aarch64}/bin/nix-shell-gui
        grep -q "${aarch64}" ${aarch64Closure}/store-paths
        touch $out
      '';

  # INVENTORY: module.3.5
  module-3-5 = vmTest;

  # INVENTORY: docs.3.5
  docs-3-5 = vmTest;
}

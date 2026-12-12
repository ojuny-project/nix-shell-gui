{
  description = "nix-shell-gui checks CI target";

  inputs.target.url = "path:../..";
  inputs.nixpkgs.follows = "target/nixpkgs";

  outputs =
    { self, target, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];

      mkFull =
        system:
        let
          pkgs = import nixpkgs { inherit system; };
          lib = pkgs.lib;
          binaryInfo =
            if builtins.pathExists (target.outPath + "/binary-url.json") then
              builtins.fromJSON (builtins.readFile (target.outPath + "/binary-url.json"))
            else
              null;
          checks =
            target.checks.${system}
            // import ../../tests/light-nix/checks.nix {
              self = target;
              inherit pkgs lib binaryInfo;
              source = target.outPath;
            };
        in
        pkgs.linkFarm "nix-shell-gui-checks-full-${system}" (
          lib.mapAttrsToList (name: check: { inherit name; path = check; }) checks
        );
    in
    {
      hydraJobs = builtins.listToAttrs (
        map (system: {
          name = system;
          value = { full = mkFull system; };
        }) systems
      );
    };
}

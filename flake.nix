{
  description = "Control the Creative Sound BlasterX G6 USB DAC/amp";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forEachSystem = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forEachSystem (pkgs: {
        default = pkgs.callPackage ./packaging/nix/package.nix { };
      });
      nixosModules.default = import ./packaging/nix/module.nix self;
    };
}

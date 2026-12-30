# Earthing and lightning protection concept

Applies to both designs.

Concept only. Conductor sizes, resistances and separation distances are not calculated.

## Earthing and bonding

1. The site is assumed to keep its existing LV earthing arrangement at the 11/0.4 kV transformer. The network operator and site records must confirm it.
2. The PV switchboard, inverter frames, cable armour, trays and array frames bond to the main earthing terminal. A bonding conductor follows each AC feeder tray to the roof.
3. Module frames and rails are bonded along every row. Joints between dissimilar metals use tested bonding clips.
4. The DC side is not earthed. The inverters have no galvanic isolation, so insulation resistance monitoring and residual current detection inside the inverter provide the DC earth-fault protection. Confirm both functions on the datasheet.
5. Feeder armour alone is not assumed to be an adequate protective conductor. Check earth-fault loop impedance and disconnection time before fixing the 200 A breaker.

## Lightning and surge

1. First establish whether the building already has a lightning protection system.
2. If there is none, a BS EN 62305 risk assessment decides whether the array changes the need for one.
3. If there is one, keep the array inside its protected zone and outside the separation distance. If the distance cannot be kept, bond the array to the system and use surge devices rated for partial lightning current.
4. The base design uses the Type II surge devices built into the inverters on both sides, plus one at the PV switchboard. The type at the switchboard depends on item 3.
5. Route positive and negative string cables together to keep induction loops small.

## What the risk assessment must settle

Collection area and flash density, loss types that matter to the owner, need and class of protection, separation distance at each row, surge device types and positions, and inspection duties.

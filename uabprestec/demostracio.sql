INSERT INTO model_material (nom, categoria)
SELECT 'Portàtil bàsic', 'Portàtils'
WHERE NOT EXISTS (
    SELECT 1 FROM model_material WHERE nom = 'Portàtil bàsic' AND categoria = 'Portàtils'
);

INSERT INTO model_material (nom, categoria)
SELECT 'Càmera compacta', 'Càmeres'
WHERE NOT EXISTS (
    SELECT 1 FROM model_material WHERE nom = 'Càmera compacta' AND categoria = 'Càmeres'
);

INSERT INTO model_material (nom, categoria)
SELECT 'Projector portàtil', 'Projectors'
WHERE NOT EXISTS (
    SELECT 1 FROM model_material WHERE nom = 'Projector portàtil' AND categoria = 'Projectors'
);

INSERT INTO model_material (nom, categoria)
SELECT 'Micròfon USB', 'Àudio'
WHERE NOT EXISTS (
    SELECT 1 FROM model_material WHERE nom = 'Micròfon USB' AND categoria = 'Àudio'
);

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'PORT-001', 1, 0
FROM model_material m
WHERE m.nom = 'Portàtil bàsic' AND m.categoria = 'Portàtils'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'PORT-001');

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'CAM-001', 1, 0
FROM model_material m
WHERE m.nom = 'Càmera compacta' AND m.categoria = 'Càmeres'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'CAM-001');

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'PROJ-001', 1, 0
FROM model_material m
WHERE m.nom = 'Projector portàtil' AND m.categoria = 'Projectors'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'PROJ-001');

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'MIC-001', 1, 0
FROM model_material m
WHERE m.nom = 'Micròfon USB' AND m.categoria = 'Àudio'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'MIC-001');


INSERT INTO model_material (nom, categoria)
SELECT 'Kit Arduino', 'Kits d’Arduino'
WHERE NOT EXISTS (
    SELECT 1 FROM model_material WHERE nom = 'Kit Arduino' AND categoria = 'Kits d’Arduino'
);

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'ARD-001', 1, 0
FROM model_material m
WHERE m.nom = 'Kit Arduino' AND m.categoria = 'Kits d’Arduino'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'ARD-001');

INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
SELECT m.id, 'PORT-002', 1, 0
FROM model_material m
WHERE m.nom = 'Portàtil bàsic' AND m.categoria = 'Portàtils'
  AND NOT EXISTS (SELECT 1 FROM unitat WHERE codi_inventari = 'PORT-002');

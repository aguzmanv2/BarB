"""Catálogo de cortes del modelo de Estilo IA: el texto de cada corte (lo que se le pide a flux-3-image), los ajustes por forma
de rostro y la selección del TOP3 según forma y tipo de cabello (1A-4C). Viene del cuaderno de Colab
`BarB_rostro_cabello_klein.ipynb` (celda "Catálogo de cortes"). Las funciones son puras, sin red ni GPU.

Formas de rostro en minúscula ('ovalado', 'redondo', 'cuadrado', 'alargado', 'corazon'); tipos '1A'...'4C'.
"""
N_ESTILOS = 3   # cuantos cortes generar por foto
CONSERVAR = ("Keep the person's face, identity, skin tone, facial hair, expression, clothes, pose, lighting "
             "and background exactly the same. Only change the hair.")
TIPO_A_TEXTURA = {'1A':'liso','1B':'liso','1C':'liso','2A':'ondulado','2B':'ondulado','2C':'ondulado',
                  '3A':'rizado','3B':'rizado','3C':'rizado','4A':'afro','4B':'afro','4C':'afro'}

# Solo en rizado (3A-3C) se agrega al prompt la textura y el tipo; en liso, ondulado y afro el modelo toma la textura de la foto.
TEXTURA_RIZADO = 'His hair is naturally curly. '
NEUTROS = {'buzz_cut', 'buzz_cut_parejo'}   # sin volumen arriba: el tipo de cabello no cambia el corte
TIPO_TEXTO = {
    '3A': 'His hair has loose, springy curls. ',
    '3B': 'His hair has tight, bouncy curls. ',
    '3C': 'His hair has tight, dense curls with lots of volume. ',
}

# Texto de cada corte (lo que se le pide al modelo)
ESTILO_TEXTO = {
    # Liso (1A-1C)
    'textured_french_crop': 'Change his haircut to a French crop: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the hair 5 to 7 cm long, with natural movement, falling forward over the forehead across the full width of the head, from temple to temple. Cut a short, blunt fringe that covers the whole forehead evenly from the left temple to the right temple, with no gaps, no bare areas and no short hair on either side of the fringe, ending about 2 cm above the eyebrows, centered. No spikes, no standing or pointed strands, no crest and no sweep to either side. ',
    'taper_fade_fringe': 'Change his haircut to a taper fade with a fringe: the sides are tapered short but not shaved to the skin, keeping a visible layer of hair, with the taper starting low above the ears and rising only up to just above the height of the eyebrows. Blend the sides smoothly into the top with no harsh line, and taper down short along the neckline only. On top, keep the hair 7 to 10 cm long, with a long, smooth fringe of soft strands lying together and falling forward over the forehead down to just above the eyebrows, centered and even on both sides, in a smooth, well-combed finish. The strands lie flat and point forward and down, never up or outward. No spikes, no pointed standing strands, no messy or rough texture and no sweep to either side. ',
    'low_taper_fade_volumen': 'Change his haircut to a low taper fade with volume on top: short sides with the taper starting low, just above the ears, leaving about 1 cm of hair at the temples and sideburns, and fading to the skin only along the neckline. On top, keep the hair 6 to 9 cm long, with natural volume lifted at the roots and a soft texture, brushed forward and slightly up from the forehead and falling in soft, smooth strands. Keep the top full and centered. No spikes, no pointed standing strands, no crest and no sweep to either side. ',
    'middle_part_layers': 'Change his haircut to a middle part with layers, curtain style: the hair is parted exactly in the center and falls to both sides of the forehead like curtains, with soft, light layers. Keep the hair on top 8 to 12 cm long, with the front pieces reaching about the cheekbones, framing the face. Let the sides blend into the layers and end around ear level, with no shaved, faded or undercut areas. Keep the back layered and neat, reaching the nape. No spikes and no volume at the crown. ',
    'side_part': "Change his haircut to a classic gentleman's side part: the sides are cut short and even, about 1.5 cm of hair all over, with the ears uncovered, no fade, no skin showing and no shaved look. Hair on top combed smoothly to one side, with one single sharp, defined part line and no other part: no second part line, no double part and no extra lines or grooves in the hair on top. ",
    'side_swept_fringe': 'Change his haircut to a side-swept fringe: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the hair 5 to 7 cm long, with a fringe cut in soft, light, feathered layers that starts from a part on the left side of his head and falls forward and diagonally across the forehead, covering most of the forehead and ending just above the eyebrows, with the hair lying flat against the head and not lifted at the roots. One single, soft part and no other part: no second part line and no double part. The strands lie flat and point to the right and down, never up or outward. No spikes, no standing or pointed strands, no volume at the sides and no hair combed back off the forehead. ',
    'mod_cut_shag': 'Change his haircut to a mod cut with soft shag layers: the hair is kept at a similar medium length all around the head, with the sides kept full, 4 to 6 cm long and covering the top half of the ears, to add width at the sides. On top, keep the hair 7 to 9 cm long, cut in soft, light layers that frame the face, with a full, even fringe that falls forward over the forehead from temple to temple, ending about 2 cm above the eyebrows, with the eyebrows fully visible. Keep the layers smooth and natural, brushed forward and slightly down. No fade, no taper, no shaved or undercut areas, no spikes, no standing strands and no volume at the crown, with the top flat and not domed. ',
    'buzz_cut_parejo': 'Change his haircut to a short, even buzz cut: the hair is clippered to the same length all over the head, about 10 mm on top and on the sides, with no fade, no taper and no skin showing. The sides are the same length, the same dark color and the same density as the top, and the short hair fills in the temples and the sideburn area from temple to temple: the hair above the ears is as thick and as dark as the hair on top, with no lighter, thinner or patchy areas, no bare spots and no skin showing at the temples. Keep the natural hairline, with no part, no lines or swirl marks, no fringe, no length and no styling on top. ',
    'pompadour_liso': 'Change his haircut to a pompadour: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the hair 9 to 11 cm long at the front and 6 to 7 cm toward the crown, lifted at the roots and swept smoothly up and back from the forehead in a rounded roll, with clear height above the forehead and a smooth, well-combed finish. The forehead is fully visible, with no fringe. No spikes, no pointed or standing strands, no messy texture and no volume at the sides. ',
    'quiff_liso': 'Change his haircut to a quiff: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the hair 6 to 8 cm long at the front, lifted at the roots and combed smoothly up and slightly back from the forehead in a soft, rounded wave about 3 cm high, with the strands lying together in a smooth, well-combed finish, lower than a pompadour. The forehead is visible, with no fringe. No spikes, no pointed or standing strands, no messy or rough texture and no volume at the sides. ',
    'undercut_liso': 'Change his haircut to an undercut: the sides and back are clipped short, about 4 mm all over, with a clear, sharp contrast between the short sides and the much longer top and no gradual blending. On top, keep the hair 7 to 9 cm long, lifted at the roots and combed smoothly up and back with the strands lying together, in a smooth, well-combed finish with moderate height. The forehead is visible, with no fringe. No spikes, no pointed or standing strands, no messy or rough texture and no volume at the sides. ',
    'faux_hawk_liso': 'Change his haircut to a short, natural-looking faux hawk with a low fade. The sides and back are short, with a smooth, even low fade that leaves about 3 mm of hair around the ears and nape; the fade starts above the temples, and the temples and sideburns keep their natural hairline. There are no shaved lines, no parting lines and no carved lines at the sides, and the top blends into the sides gradually without a hard line. The top is 5 to 6 cm long and covers the entire top of the head, from the natural front hairline back to the crown, and is as wide as the head at the temples, so the volume sits across the whole forehead area and not in a narrow center strip. The whole top is brushed straight up and slightly forward from the natural hairline, standing upright in a full, wide, raised front about 3 to 4 cm high. It is not combed back, not swept to either side and has no side part. The texture is natural and slightly tousled, as if finger-styled with a little matte clay: the strands lift together in loose, softly separated groups with rounded, layered ends, with no sharp pointed tips, no gel and no wet or shiny look. The hair keeps its natural color and thickness. The whole haircut is perfectly symmetrical: the left and right sides are mirror images of each other, with the same fade height, the same hairline at both temples, and the same volume and direction on both sides of the top. ',
    # Ondulado (2A-2C)
    'fringe_taper_fade': 'Change his haircut to a fringe taper fade: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples and sideburns, not down to the skin. On top, keep the hair 7 to 9 cm long with a long fringe that falls forward over the forehead, centered, covering most of the forehead and ending just above the eyebrows, with soft natural waves lying flat against the head, not lifted at the roots. No sweep to either side, no volume at the sides and no hair combed back or up off the forehead. ',
    'low_taper_fade': 'Change his haircut to a low taper fade: the sides are kept short, with the fade starting low, just above the ears, and blending up only to the lower part of the eyebrows. Leave about 1 cm of visible hair at the temples and sideburns, not down to the skin. Along the neckline, fade to the skin. On top, keep the hair 5 to 10 cm long with soft waves, combed forward and centered. Do not sweep the hair to either side. ',
    'modern_mullet': 'Change his haircut to a modern mullet: short, tapered sides above the ears, with no shaved or undercut areas. On top, a short, soft fringe with gentle, natural texture, slightly tousled and brushed forward. The back hair is only slightly longer than the sides: it reaches the nape and stays well above the collar, with a smooth, natural length and a little volume over the shoulders (about 4 on a scale of 1 to 10). ',
    'french_crop_ondulado': 'Change his haircut to a textured French crop with wavy hair: short sides with a taper fade and a short blunt fringe cut straight across the forehead, with soft waves on top. ',
    'curly_curtains': 'Change his haircut to curly curtains with a middle part: the hair on top is parted in the center and the soft waves fall to both sides of the forehead, like curtains, with natural volume. Keep the sides short and tapered, ending above the ears, and keep the back neat. ',
    'curly_undercut': 'Change his haircut to a curly undercut: the sides and back are shaved very short and faded to the skin, with the hair on top kept longer, 8 to 12 cm, with soft waves and natural volume. Keep the top full and centered, with no spikes, no crest and no sweep to either side. ',
    'high_fade_ondulado': 'Change the haircut to a medium-low skin fade: start the fade at the sides with a 3 to 4 guard, leaving about 1 cm of visible hair on the sides and the nape. Keep the fade low, blending up to the height of the ears only, not rising to the temples or the crown. On top, keep the hair 5 to 10 cm long, keeping his natural soft waves and natural volume, not straightened. Let the hair fall forward over the forehead, reaching the middle of the forehead, not the crown. Keep the fringe centered and even on both sides. Do not sweep, comb or fall the hair to either side. ',
    # Rizado (3A-3C); curly_top, buzz_cut tambien se usan en afro y mullet_shag en 2B/2C
    'curly_top': 'Change his haircut to a curly top: the sides and back are cut short with a mid skin fade, and the hair on top is kept 6 to 8 cm long, with defined curls stacked upward from the roots in a full, rounded dome shape, about the same height all over the top. The forehead stays visible, with no fringe and no curls falling over it. The top is centered and symmetrical, not swept to either side. The curls stay soft and defined, with no gel and no wet look. ',
    'taper_fade': 'Change the haircut to a taper fade: the sides are kept short, with the fade starting low, just above the ears, and blending up only to the lower part of the eyebrows. Leave about 1 cm of visible hair at the temples and sideburns, not down to the skin. Along the neckline, fade to the skin. On top, keep the hair 5 to 7 cm long, falling forward over the forehead, combed toward the front and centered. Do not sweep the hair to either side. ',
    'mullet_shag': 'Change the haircut to a modern curly shag mullet: soft curls on top with natural volume, but no spikes and no crest. Make the fringe short and dense, with curls covering the forehead from temple to temple and ending just above the eyebrows, never below them. Let the sides fall to ear length, covering the ears, with no shaved, faded or undercut areas. Keep the back and sides the same length, with the curls falling down to the nape. Keep the side hair pressed flat against the head up to the height of the ears, with no loose curls and no puffy volume at the sides. Only the curls at the back should fall over the shoulders. ',
    'fringe_taper_fade_rizado': 'Change his haircut to a fringe taper fade: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples and sideburns, not down to the skin. On top, keep the hair 7 to 9 cm long with a long fringe that falls forward over the forehead, centered, covering most of the forehead and ending just above the eyebrows, with soft natural curls lying flat against the head, not lifted at the roots. No sweep to either side, no volume at the sides and no hair combed back or up off the forehead. ',
    'curly_undercut_rizado': 'Change his haircut to a curly undercut: the sides and back are shaved very short and faded to the skin, with the hair on top kept longer, 8 to 12 cm, with defined curls and natural volume. Keep the top full and centered, with no spikes, no crest and no sweep to either side. ',
    'curly_curtains_rizado': 'Change his haircut to curly curtains with a middle part: the hair on top is parted in the center and the soft curls fall to both sides of the forehead, like curtains, with natural volume. Keep the sides short and tapered, ending above the ears, and keep the back neat. ',
    'curly_quiff': 'Change his haircut to a curly quiff: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the curls 7 to 9 cm long at the front, brushed straight up and slightly forward, not combed back, not swept to either side and with no side part, forming a full, rounded, raised front about 4 to 5 cm higher than the hair at the back. The top is centered and perfectly symmetrical, with the same amount of hair on both sides. The curls stay soft and defined, with no gel, no wet look and no sharp or pointed strands. ',
    'curly_side_part': 'Change his haircut to a curly side part: short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples. On top, keep the curls 5 to 7 cm long, with a clearly visible part on one side of the head, about 3 cm from the center, where a thin line of scalp shows from the front hairline back. The larger section of curls falls over the forehead toward the opposite side and the smaller section falls toward the side of the part, so the two sections clearly separate along the part. The hair is not combed back, not slicked and not a centered fringe. The curls stay soft and defined, with no gel and no wet look. ',
    'high_fade_rizado': 'Change the haircut to a medium-low skin fade: start the fade at the sides with a 3 to 4 guard, leaving about 1 cm of visible hair on the sides and the nape. Keep the fade low, blending up to the height of the ears only, not rising to the temples or the crown. On top, keep the hair 5 to 10 cm long, keeping his natural curls and natural volume, not straightened. Let the hair fall forward over the forehead, reaching the middle of the forehead, not the crown. Keep the fringe centered and even on both sides. Do not sweep, comb or fall the hair to either side. ',
    'curly_high_top': 'Change his haircut to a curly high top: the sides and back are cut short with a mid skin fade, and the hair on top is kept 8 to 10 cm long, with the curls standing straight up from the roots in a full, rounded, level top that is clearly taller than the sides. The top is centered and symmetrical, not swept to either side. The curls stay soft and defined, with no gel and no wet look. ',
    'buzz_cut': 'Change his haircut to a short even buzz cut, clippered all over. ',
    # Afro (4A-4C); high_fade tambien se usa en las demas
    'afro_taper': 'Change his haircut to an afro taper: the sides and back are cut short with a low taper fade ending above the ears and fading to the skin along the neckline, leaving about 1 cm of hair at the temples and sideburns. On top, keep his natural coils 6 to 8 cm long, shaped into a soft, rounded, even top that is centered and symmetrical, not combed forward and not swept to either side. The coils stay natural and defined, with no gel and no wet look. ',
    'rounded_afro': 'Change his haircut to a full rounded afro: the sides and back are only lightly tapered, ending above the ears with about 2 cm of hair, and the hair on top and around the crown is kept 10 to 12 cm long, shaped into a full, even, round natural afro with volume at the sides and on top, symmetrical and centered. The coils stay soft and defined, with no gel and no wet look. ',
    'sponge_twists': 'Change his haircut to sponge twists with a taper fade: the sides and back are short with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples, and the hair on top is kept 3 to 5 cm long, twisted into small, even, defined spiral coils about the size of a fingertip over the whole top, like those made with a curl sponge. Each coil is a short, tight spiral and not a thick rope-like twist, forming a rounded top that is centered and symmetrical. No gel and no wet look. ',
    'afro_undercut': 'Change his haircut to an afro undercut: the sides and back are shaved very short and faded to the skin, with the hair on top kept longer, 8 to 12 cm, keeping his natural tight coils, not loosened or stretched into curls, with natural volume. Keep the top full and centered, with no spikes, no crest and no sweep to either side. The coils stay natural and defined, with no gel and no wet look. ',
    'afro_high_top': 'Change his haircut to an afro high top: the sides and back are cut short with a mid skin fade, and the hair on top is kept 8 to 10 cm long, keeping his natural tight coils as one soft, fluffy, rounded mass, not twisted, not separated into thick clumps or rope-like strands, packed upright into a full, rounded, level top with a smooth outline, clearly taller than the sides, with no strands sticking out. The top is centered and symmetrical, not swept to either side. The coils stay natural and defined, with no gel and no wet look. ',
    'frohawk': 'Change his haircut to a frohawk: the sides and back are cut short with a mid fade to the skin, and a wide strip of his natural tight coils 8 to 10 cm long runs from temple to temple across the front hairline back to the crown, standing up in a soft, rounded, fluffy shape, tapering only slightly toward the back. Keep the coils as natural coils, not twisted, not locked and not in rope-like strands, with a soft rounded outline and no pointed tips. The strip is centered and symmetrical, with no spikes and no pointed ridge. No gel and no wet look. ',
    'flat_top': 'Change his haircut to a flat top: the sides and back are cut short with a skin fade, and the hair on top is kept 5 to 7 cm long, packed upright into a level, flat top with squared corners, all at the same height, centered and symmetrical. The coils stay natural, with no gel and no wet look. ',
    'high_fade': 'Change the haircut to a medium-low skin fade: start the fade at the sides with a 3 to 4 guard, leaving about 1 cm of visible hair on the sides and the nape. Keep the fade low, blending up to the height of the ears only, not rising to the temples or the crown. On top, keep the hair 5 to 10 cm long. Let the hair fall forward over the forehead, reaching the middle of the forehead, not the crown. Keep the fringe centered and even on both sides. Do not sweep, comb or fall the hair to either side. ',
}

# Ajuste por forma: que declara cada corte. valores = numeros/frases que una forma puede sustituir (deben aparecer una sola vez en el texto);
# ya_dice = ideas que el texto ya expresa (la frase de la forma se omite); bloquea = partes que no se tocan.
AJUSTE_CORTE = {
    'textured_french_crop': dict(valores={'largo_arriba': '5 to 7 cm', 'lados_taper': 'short sides with a low taper fade ending above the ears, leaving about 1 cm of hair at the temples.', 'flequillo': 'Cut a short, blunt fringe that covers the whole forehead evenly from the left temple to the right temple, with no gaps, no bare areas and no short hair on either side of the fringe, ending about 2 cm above the eyebrows, centered.'}, ya_dice={'arriba_hacia_adelante', 'lados_cortos_suaves'}, bloquea={'arriba', 'lados'}),
    'taper_fade_fringe': dict(valores={}, ya_dice={'arriba_hacia_adelante'}, bloquea={'arriba', 'lados'}),
    'low_taper_fade_volumen': dict(valores={}, ya_dice=set(), bloquea={'lados'}),
    'middle_part_layers': dict(valores={'largo_capas': '8 to 12 cm'}, ya_dice=set(), bloquea={'lados'}),
    'side_part': dict(valores={}, ya_dice={'lados_1_5cm_sin_piel', 'lados_cortos_o_degradado'}, bloquea=set()),
    'side_swept_fringe': dict(valores={}, ya_dice={'arriba_hacia_adelante'}, bloquea={'arriba', 'lados'}),
    'mod_cut_shag': dict(valores={}, ya_dice={'arriba_hacia_adelante'}, bloquea={'arriba', 'lados'}),
    'buzz_cut_parejo': dict(valores={}, ya_dice=set(), bloquea={'arriba', 'lados'}),
    'pompadour_liso': dict(valores={}, ya_dice=set(), bloquea={'arriba', 'lados'}),
    'quiff_liso': dict(valores={}, ya_dice=set(), bloquea={'arriba', 'lados'}),
    'undercut_liso': dict(valores={}, ya_dice=set(), bloquea={'arriba', 'lados'}),
    'faux_hawk_liso': dict(valores={}, ya_dice=set(), bloquea={'arriba', 'lados'}),
}

# Ajustes por forma: 'valores' sustituye numeros; 'lados' / 'arriba' = (idea, frase corta) que se agrega al final del prompt del corte.
AJUSTE_FORMA = {
    'ovalado': {},
    'redondo': {'lados': ('lados_cortos_pegados', "Keep the sides short and close to the head, with no volume at the sides. "),
                'arriba': ('arriba_altura_frente', "Add about 2 cm of extra height at the front of the top, lifted at the roots. ")},
    'cuadrado': {'valores': {'flequillo': 'Cut a short, textured fringe with a soft, feathered edge instead of a straight line and no pointed tips, still covering the forehead from the left temple to the right temple with no gaps and no bare areas, ending about 2 cm above the eyebrows, centered.'},
                 'lados': ('lados_cortos_o_degradado', "Keep the sides short or lightly faded, with no volume at the sides. "),
                 'arriba': ('arriba_altura_volumen', "Add height and volume on top, lifted at the roots. ")},
    'alargado': {'valores': {'largo_arriba': '4 to 5 cm', 'lados_taper': 'short sides with about 1.5 cm of hair, the same dark color and the same density as the top, filling in the temples and the sideburn area, with no taper, no fade, no skin showing and no lighter or thinner areas.'},
                 'lados': ('lados_1_5cm_sin_piel', "Keep about 1.5 cm of hair on the sides, with no skin showing, so the head looks wider. ")},
    'corazon': {'valores': {'lados_taper': 'short sides with about 1.5 cm of hair, the same dark color and the same density as the top, filling in the temples and the sideburn area, with no taper, no fade, no skin showing and no lighter or thinner areas.'},
                'lados': ('lados_1_5cm_sin_piel', "Keep some length at the sides, about 1.5 cm at ear level, with no skin showing. "),
                'arriba': ('arriba_hacia_adelante', "Let the top fall forward over the forehead. ")},
}

# TOP3 por forma de rostro
# Lista ordenada por forma (1.o = mas recomendado), por textura. El pool del tipo de cabello filtra y completa.
LISTA_FORMA = {'liso': {
    'ovalado':  ['textured_french_crop', 'taper_fade_fringe', 'low_taper_fade_volumen', 'middle_part_layers', 'side_part'],
    'redondo':  ['pompadour_liso', 'quiff_liso', 'undercut_liso', 'side_part', 'faux_hawk_liso', 'low_taper_fade_volumen'],   # pompadour y faux hawk solo 1B/1C; LTFV (que no nombro el dueño) queda al final
    'cuadrado': ['pompadour_liso', 'quiff_liso', 'buzz_cut_parejo', 'textured_french_crop', 'side_part', 'undercut_liso', 'taper_fade_fringe'],   # pompadour solo 1B/1C; quiff y undercut 1A-1C
    'alargado': ['textured_french_crop', 'side_part', 'mod_cut_shag', 'buzz_cut_parejo', 'middle_part_layers'],
    'corazon':  ['side_swept_fringe', 'textured_french_crop', 'middle_part_layers', 'side_part'],
}, 'ondulado': {   # listas del dueño (los 3 primeros de cada forma) + el resto de cortes de ondulado al final
    'ovalado': ['fringe_taper_fade', 'low_taper_fade', 'modern_mullet', 'french_crop_ondulado', 'curly_curtains', 'curly_undercut', 'high_fade_ondulado'],
    'redondo': ['low_taper_fade', 'curly_undercut', 'high_fade_ondulado', 'fringe_taper_fade', 'modern_mullet'],
    'cuadrado': ['fringe_taper_fade', 'low_taper_fade', 'french_crop_ondulado', 'curly_undercut', 'high_fade_ondulado', 'modern_mullet'],
    'alargado': ['fringe_taper_fade', 'french_crop_ondulado', 'curly_curtains', 'low_taper_fade', 'modern_mullet'],
    'corazon': ['curly_curtains', 'fringe_taper_fade', 'french_crop_ondulado', 'low_taper_fade', 'modern_mullet'],
}, 'rizado': {   # borrador aprobado por el dueño (3A-3C); los 3 primeros son el TOP3
    'ovalado': ['curly_top', 'taper_fade', 'mullet_shag', 'fringe_taper_fade_rizado', 'curly_undercut_rizado', 'curly_curtains_rizado', 'curly_quiff', 'curly_side_part', 'buzz_cut'],
    'redondo': ['curly_quiff', 'curly_undercut_rizado', 'taper_fade', 'mullet_shag', 'high_fade_rizado', 'curly_high_top', 'buzz_cut'],
    'cuadrado': ['curly_top', 'curly_quiff', 'taper_fade', 'curly_undercut_rizado', 'curly_side_part', 'high_fade_rizado', 'buzz_cut'],
    'alargado': ['fringe_taper_fade_rizado', 'curly_curtains_rizado', 'mullet_shag', 'taper_fade', 'curly_side_part', 'buzz_cut'],
    'corazon': ['curly_curtains_rizado', 'fringe_taper_fade_rizado', 'mullet_shag', 'curly_top', 'taper_fade', 'curly_side_part'],
}, 'afro': {   # borrador aprobado por el dueño (4A-4C); los 3 primeros son el TOP3
    'ovalado': ['afro_taper', 'curly_top', 'sponge_twists', 'rounded_afro', 'afro_high_top', 'afro_undercut', 'high_fade', 'frohawk', 'buzz_cut'],
    'redondo': ['afro_high_top', 'frohawk', 'afro_taper', 'flat_top', 'afro_undercut', 'curly_top', 'sponge_twists', 'high_fade', 'buzz_cut'],
    'cuadrado': ['afro_high_top', 'flat_top', 'afro_taper', 'curly_top', 'afro_undercut', 'sponge_twists', 'rounded_afro', 'buzz_cut'],
    'alargado': ['rounded_afro', 'sponge_twists', 'afro_taper', 'curly_top', 'buzz_cut'],
    'corazon': ['sponge_twists', 'afro_taper', 'curly_top', 'rounded_afro', 'buzz_cut'],
}}
# Cortes disponibles por tipo; el orden es el que se usa para completar (TOP3 actual del tipo primero).
POOL_TIPO = {
    '1A': ['textured_french_crop', 'taper_fade_fringe', 'middle_part_layers', 'side_part', 'side_swept_fringe', 'mod_cut_shag', 'buzz_cut_parejo', 'quiff_liso', 'undercut_liso'],
    '1B': ['textured_french_crop', 'low_taper_fade_volumen', 'middle_part_layers', 'side_part', 'side_swept_fringe', 'mod_cut_shag', 'buzz_cut_parejo', 'pompadour_liso', 'quiff_liso', 'undercut_liso', 'faux_hawk_liso'],
    '1C': ['textured_french_crop', 'low_taper_fade_volumen', 'side_part', 'side_swept_fringe', 'mod_cut_shag', 'buzz_cut_parejo', 'pompadour_liso', 'quiff_liso', 'undercut_liso', 'faux_hawk_liso'],
    # ondulado: mismo pool en 2A, 2B y 2C; mullet_shag solo en 2B/2C. Los cambios por tipo se esperan en 3A-4C
    '2A': ['fringe_taper_fade', 'low_taper_fade', 'modern_mullet', 'french_crop_ondulado', 'curly_curtains', 'curly_undercut', 'high_fade_ondulado'],
    '2B': ['fringe_taper_fade', 'low_taper_fade', 'modern_mullet', 'french_crop_ondulado', 'curly_curtains', 'curly_undercut', 'high_fade_ondulado', 'mullet_shag'],
    '2C': ['fringe_taper_fade', 'low_taper_fade', 'modern_mullet', 'french_crop_ondulado', 'curly_curtains', 'curly_undercut', 'high_fade_ondulado', 'mullet_shag'],
    # rizado: 3A y 3B tienen flequillo y cortinas; 3C no (los rizos apretados no los sostienen); high top solo 3B/3C
    '3A': ['curly_top', 'taper_fade', 'mullet_shag', 'fringe_taper_fade_rizado', 'curly_undercut_rizado', 'curly_curtains_rizado', 'curly_quiff', 'curly_side_part', 'high_fade_rizado', 'buzz_cut'],
    '3B': ['curly_top', 'taper_fade', 'mullet_shag', 'fringe_taper_fade_rizado', 'curly_undercut_rizado', 'curly_curtains_rizado', 'curly_quiff', 'curly_side_part', 'high_fade_rizado', 'buzz_cut', 'curly_high_top'],
    '3C': ['curly_top', 'taper_fade', 'mullet_shag', 'curly_undercut_rizado', 'curly_quiff', 'curly_side_part', 'high_fade_rizado', 'curly_high_top', 'buzz_cut'],
    # afro: high top solo 4B/4C, flat top solo 4C (piden pelo denso)
    '4A': ['afro_taper', 'curly_top', 'sponge_twists', 'rounded_afro', 'afro_undercut', 'high_fade', 'frohawk', 'buzz_cut'],
    '4B': ['afro_taper', 'curly_top', 'sponge_twists', 'rounded_afro', 'afro_undercut', 'high_fade', 'frohawk', 'buzz_cut', 'afro_high_top'],
    '4C': ['afro_taper', 'curly_top', 'sponge_twists', 'rounded_afro', 'afro_undercut', 'high_fade', 'frohawk', 'buzz_cut', 'afro_high_top', 'flat_top'],
}
# Cortes que una forma NO debe recibir ni por la lista ni al completar con el pool.
EVITAR_FORMA = {
    'redondo':  {'french_crop_ondulado', 'curly_curtains', 'fringe_taper_fade_rizado', 'curly_curtains_rizado', 'rounded_afro'},   # ondulado: flequillo recto y volumen en los lados
    'cuadrado': {'curly_curtains', 'curly_curtains_rizado'},   # ondulado: volumen en los lados
    'alargado': {'pompadour_liso', 'quiff_liso', 'faux_hawk_liso', 'curly_undercut', 'high_fade_ondulado', 'curly_undercut_rizado', 'afro_undercut', 'high_fade_rizado', 'curly_quiff', 'curly_high_top', 'afro_high_top', 'high_fade', 'frohawk', 'flat_top'},                    # no agregar altura a un rostro ya largo
    'corazon':  {'pompadour_liso', 'quiff_liso', 'undercut_liso', 'faux_hawk_liso', 'curly_undercut', 'high_fade_ondulado', 'curly_undercut_rizado', 'afro_undercut', 'high_fade_rizado', 'curly_quiff', 'curly_high_top', 'afro_high_top', 'high_fade', 'frohawk', 'flat_top'},   # frente despejada y peinado hacia atras acentuan la frente ancha
}
assert all(k in ESTILO_TEXTO for p in POOL_TIPO.values() for k in p)
for _k, _a in AJUSTE_CORTE.items():
    for _v in _a['valores'].values():
        assert ESTILO_TEXTO[_k].count(_v) == 1, (_k, _v)

FORMAS = ('ovalado', 'redondo', 'cuadrado', 'alargado', 'corazon')

# Nombre en español de cada corte (lo que ve la persona en la app).
NOMBRES = {
    # Liso
    'textured_french_crop': 'French crop texturizado', 'taper_fade_fringe': 'Taper fade con flequillo',
    'low_taper_fade_volumen': 'Taper fade bajo con volumen', 'middle_part_layers': 'Raya al medio con capas',
    'side_part': 'Raya al lado clásica', 'side_swept_fringe': 'Flequillo ladeado', 'mod_cut_shag': 'Mod cut con capas suaves',
    'buzz_cut_parejo': 'Buzz cut parejo', 'pompadour_liso': 'Pompadour', 'quiff_liso': 'Quiff', 'undercut_liso': 'Undercut',
    'faux_hawk_liso': 'Faux hawk con degradado bajo',
    # Ondulado
    'fringe_taper_fade': 'Taper fade con flequillo largo', 'low_taper_fade': 'Taper fade bajo', 'modern_mullet': 'Mullet moderno',
    'french_crop_ondulado': 'French crop ondulado', 'curly_curtains': 'Cortinas con raya al medio',
    'curly_undercut': 'Undercut ondulado', 'high_fade_ondulado': 'Degradado medio-bajo ondulado',
    # Rizado
    'curly_top': 'Curly top', 'taper_fade': 'Taper fade', 'mullet_shag': 'Mullet shag rizado',
    'fringe_taper_fade_rizado': 'Taper fade con flequillo rizado', 'curly_undercut_rizado': 'Undercut rizado',
    'curly_curtains_rizado': 'Cortinas rizadas', 'curly_quiff': 'Quiff rizado', 'curly_side_part': 'Raya al lado rizada',
    'high_fade_rizado': 'Degradado medio-bajo rizado', 'curly_high_top': 'High top rizado', 'buzz_cut': 'Buzz cut',
    # Afro
    'afro_taper': 'Afro taper', 'rounded_afro': 'Afro redondo', 'sponge_twists': 'Sponge twists', 'afro_undercut': 'Undercut afro',
    'afro_high_top': 'High top afro', 'frohawk': 'Frohawk', 'flat_top': 'Flat top', 'high_fade': 'Degradado medio-bajo',
}
assert set(NOMBRES) == set(ESTILO_TEXTO), set(NOMBRES) ^ set(ESTILO_TEXTO)


def ajustar_estilo(estilo, forma):
    """Texto base del corte con los ajustes de la forma. Devuelve (texto, notas)."""
    texto, notas = ESTILO_TEXTO[estilo], []
    aj, c = AJUSTE_FORMA.get(forma, {}), AJUSTE_CORTE.get(estilo)
    if c is None or not aj:
        return texto, notas
    for clave, nuevo in aj.get('valores', {}).items():
        base = c['valores'].get(clave)
        if base:
            texto = texto.replace(base, nuevo); notas.append(f'{clave}: {base} -> {nuevo}')
    extra = ''
    for parte in ('lados', 'arriba'):
        if parte not in aj:
            continue
        idea, frase = aj[parte]
        if parte in c['bloquea']:
            notas.append(f'{parte}: bloqueado por el corte')
        elif idea in c['ya_dice']:
            notas.append(f'{parte}: el corte ya lo dice')
        else:
            extra += frase; notas.append(f'{parte}: agregado')
    return texto + extra, notas


def construir_prompt(estilo, forma, tipo):
    """Texto del corte (con el ajuste de la forma) + textura/tipo (solo rizado) + frase de conservación. El buzz cut no lleva textura."""
    texto, _ = ajustar_estilo(estilo, forma)
    if estilo in NEUTROS:
        return texto + CONSERVAR
    return texto + (TEXTURA_RIZADO + TIPO_TEXTO[tipo] if tipo in TIPO_TEXTO else '') + CONSERVAR


def seleccionar_estilos(forma, tipo, n=N_ESTILOS):
    """TOP-n: se recorre la lista de la forma, se conservan los cortes del pool del tipo (sin los que la forma evita) y se completa con el orden del pool."""
    pool = [k for k in POOL_TIPO[tipo] if k not in EVITAR_FORMA.get(forma, ())]
    sel = [k for k in LISTA_FORMA[TIPO_A_TEXTURA[tipo]][forma] if k in pool]
    sel += [k for k in pool if k not in sel]
    return sel[:n]

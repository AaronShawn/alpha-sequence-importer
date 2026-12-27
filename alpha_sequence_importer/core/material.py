"""材质构建: 三种预设 + alpha 节点图, 全版本安全。"""

import bpy

from .utils import set_material_transparency

PRESETS = ('UNLIT', 'PRINCIPLED', 'DIFFUSE')


def build_material(name, image, has_alpha, preset='UNLIT',
                   interpolation='Linear', alpha_mode='STRAIGHT',
                   linear_colorspace=False, only_camera=False,
                   emission_strength=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)

    # 主着色器
    if preset == 'PRINCIPLED':
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        shader.location = (150, 100)
        try:
            shader.inputs["Roughness"].default_value = 0.6
        except KeyError:
            pass
    elif preset == 'DIFFUSE':
        shader = nodes.new("ShaderNodeBsdfDiffuse")
        shader.location = (150, 100)
    else:  # UNLIT: Emission, 用于叠加素材/遮罩/前景卡
        shader = nodes.new("ShaderNodeEmission")
        shader.location = (150, 100)
        try:
            shader.inputs["Strength"].default_value = emission_strength
        except KeyError:
            pass

    # 贴图
    tex = nodes.new("ShaderNodeTexImage")
    tex.location = (-250, 100)
    tex.image = image
    tex.interpolation = interpolation
    try:
        tex.extension = 'CLIP'  # 默认 Repeat 会在边缘产生渗色伪影
    except TypeError:
        pass

    # 贴图颜色 → 着色器颜色输入(否则使用默认色, 渲染成灰色!)
    # Principled 的颜色输入叫 "Base Color", Emission/Diffuse 叫 "Color"
    color_input = shader.inputs.get("Color")
    if color_input is None:
        color_input = shader.inputs[0]
    links.new(tex.outputs["Color"], color_input)

    # 图像用户设置会通过 import 端配置, 这里不碰 frame_* (节点已存在 image_user)

    if has_alpha:
        transparent = nodes.new("ShaderNodeBsdfTransparent")
        transparent.location = (150, -100)
        mix = nodes.new("ShaderNodeMixShader")
        mix.location = (350, 0)
        links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
        links.new(transparent.outputs["BSDF"], mix.inputs[1])
        links.new(shader.outputs[0], mix.inputs[2])
        links.new(mix.outputs["Shader"], out.inputs["Surface"])

        if only_camera:
            # 非相机光线全透明: 阴影/反射/GI 不受该平面影响
            light_path = nodes.new("ShaderNodeLightPath")
            light_path.location = (150, 260)
            mix2 = nodes.new("ShaderNodeMixShader")
            mix2.location = (450, 120)
            # MixShader: result = (1-Fac)*input[1] + Fac*input[2]。
            # Fac = Is Camera Ray: 相机光线(1) 取 input[2] 正常着色; 其它光线(0) 取 input[1] 全透明。
            # 旧实现两输入接反, 导致平面只对非相机光线可见(相机里反而消失)。
            links.new(light_path.outputs["Is Camera Ray"], mix2.inputs["Fac"])
            links.new(transparent.outputs["BSDF"], mix2.inputs[1])
            links.new(mix.outputs["Shader"], mix2.inputs[2])
            links.new(mix2.outputs["Shader"], out.inputs["Surface"])

        set_material_transparency(mat, "BLEND")
    else:
        links.new(shader.outputs[0], out.inputs["Surface"])
        set_material_transparency(mat, "OPAQUE")

    # 颜色空间与 alpha 解释
    from .utils import set_image_colorspace, set_image_alpha_mode
    set_image_colorspace(image, linear_colorspace)
    set_image_alpha_mode(image, alpha_mode)

    # 视口显示颜色 (实体模式可见半透明)
    try:
        mat.diffuse_color = (1.0, 1.0, 1.0, 0.6 if has_alpha else 1.0)
    except Exception:
        pass

    nodes.active = tex
    return mat, tex

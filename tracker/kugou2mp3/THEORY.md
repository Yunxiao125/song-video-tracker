KGG 解密是怎么完成的

你那个 澤野弘之 - Blue (3-6).kgg 是酷狗 v5 加密格式（.kgg），没有现成的公开解密脚本。我克隆了 QKKDecrypt 这个开源项目，直接用它的原生 Python 实现离线解密。核心逻辑都在 \_qkk\_src\\src\\Infrastructure\\kugou\_decoder.py 里，分四步：



1\. 解析文件头，识别 v5 格式

.kgg 前 1024 字节是头部，包含 magic、audio\_offset（真实音频数据偏移）、crypto\_version（这里是 5）以及一个关键的 audio\_hash。v5 和旧版 v3 的本质区别在于：v3 密钥写在文件里，v5 密钥不在文件里，而是存在酷狗本地数据库里。



2\. 解密酷狗本地数据库 KGMusicV3.db（SQLCipher）

密钥藏在 C:\\Users\\...\\AppData\\Roaming\\KuGou8\\KGMusicV3.db，这是个被 SQLCipher 加密的 SQLite 库。解密靠硬编码的 DEFAULT\_MASTER\_KEY（24 字节，见 kugou\_decoder.py 第 74 行）逐页爆破：



每页 1024 字节（PAGE\_SIZE = 0x400）

页密钥 = MD5(master\_key，在 0x10 偏移写入页码)

页 IV = 对页码做一段 seed 变换后取 MD5（\_derive\_page\_iv）

用 Windows 自带的 bcrypt.dll 做 AES-128-CBC 无填充解密（\_AesCbcNoPadding 类，纯 ctypes 调系统 API）

3\. 用 audio\_hash 反查密钥 ekey

数据库解开后，查 ShareFileItems 表的 EncryptionKeyId / EncryptionKey 两个字段，用文件头里的 audio\_hash 匹配 EncryptionKeyId，拿到对应的加密密钥 ekey。



4\. QMC 流密码解密音频

拿到 ekey 后进入 QMC 解密（酷狗/QQ音乐共用的流密码体系）：



\_derive\_key：base64 解码 + 腾讯 TEA 分组解密，得到真实密钥

密钥长度 > 300 → RC4Cipher（分段 RC4，5120 字节一段）

否则 → MapCipher（基于密钥的旋转查表 XOR）

从 audio\_offset 开始对音频字节流做流式解密

解密后检测数据头是 OggS magic，判定为 OGG 容器，输出 澤野弘之 - Blue (3-6).ogg（时长 4:06）。这一步同时也支持 .kgm/.kgma/.vpr 等格式。



关键点一句话总结：v5 的密钥不随文件走，而是存在酷狗本地的加密数据库里，所以要先用内置主密钥解开 SQLCipher 库、用文件头里的 audio\_hash 反查出 ekey，再做 QMC 流解密。


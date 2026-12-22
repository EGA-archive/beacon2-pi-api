## Managing configuration

### Generic configuration

The beacon needs some configuration in order to show the correct mappings or information. If this is the first time you are deploying beacon, please copy the contents of [conf.py](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/conf/conf_default.py) and paste them in [conf.py](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/conf/conf.py) replacing any other content. This second file is the one that you are allowed to modify. When a version update happens, new variables can potentially be added to the default file, which you can then paste them to conf.py modifying their values accordingly. The conf.py file will never be modified by an update, is the one intended to be used by the user. 

#### Configure your domain

The variable **uri** is a critical one for showing the correct domain in the mappings of your beacon. The **uri_subpath** will be added behind this **uri** variable, in case there is an extension of the domain for your beacon. In case you are deploying the API through a (nginx) proxy, see next paragraph: Tips for configuring a nginx proxy compatible with Beacon PI.

#### Tips for configuring a nginx proxy compatible with BeaconPI conf.py uri and uri_subpath vars

If you are building a nginx proxy on top of beacon PI instance, the configuration of your nginx proxy can be a bit tricky if you don't have in mind what do uri and uri_subpath do. First of all, uri sets the root url of your beacon, and uri_subpath adds an extension to each of the endpoints' routes.
This means, that if you want to add a nginx proxy with an extension between the root url and the /api (uri_subpath), you will need to set the extension to the root url of the localhost, like this:
```nginx
location /extension/api/ {
    proxy_pass http://localhost:5050;

    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

And your conf.py variables will need to look like:
```bash
uri = 'https://<yourdomain>'
uri_subpath = '/extension/api'
complete_url = uri + uri_subpath
```

